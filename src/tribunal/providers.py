"""LLM providers behind one interface. Switching provider is a config change.

A provider knows how to (1) build its request, (2) make the API call (the one place the
network is touched, injectable for tests), (3) read a response into a ``Reply`` with the
same fields whatever the provider, and (4) replay a model turn in a retry.
"""
from __future__ import annotations

import copy
import json
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Callable, Literal

from tribunal.budget import estimate_usd
from tribunal.config import load_env

Outcome = Literal[
    "ok", "invalid", "refusal", "max_tokens", "schema_enforcement_failed", "other_stop", "api_error",
    "budget_refused",  # the budget guard stopped the call: nothing was sent
]


@dataclass
class Reply:
    """A provider's response in one shape."""

    text: str | None  # the model's reply text (thought parts excluded)
    stop_reason: str | None  # the provider's own stop / finish reason, as a string
    outcome: Outcome  # "ok" only for a normal stop
    model: str
    request_id: str | None
    raw: dict[str, Any]  # the raw response, JSON-safe
    input_tokens: int = 0
    output_tokens: int = 0  # visible output; excludes thinking where the provider reports it apart
    thinking_tokens: int = 0  # reported separately by Gemini; included in output_tokens on Anthropic
    cache_read_input_tokens: int = 0
    cache_creation_input_tokens: int = 0
    problem: str | None = None  # why the attempt failed, in plain words (when outcome != "ok")
    cost_usd: float | None = None  # what the provider says the call cost (OpenRouter only)
    host: str | None = None  # OpenRouter: the company that served the model for this call


RETRYABLE_STATUS = frozenset({408, 429, 500, 502, 503, 504, 529})


@dataclass(frozen=True)
class Transient:
    status: int | None  # HTTP status, or None for a connection error
    retry_after_s: float | None = None  # the server's Retry-After, if it sent one


def _retry_after(headers: Any) -> float | None:
    try:
        value = headers.get("retry-after") if headers is not None else None
        return max(0.0, float(value)) if value is not None else None
    except (TypeError, ValueError, AttributeError):
        return None  # a date, or something else we do not parse: use our own backoff


def _transport_errors() -> tuple[type[Exception], ...]:
    """Connection-level errors of whichever HTTP library google-genai uses here (httpx or httpx2)."""
    found: list[type[Exception]] = []
    for name in ("httpx", "httpx2"):
        try:
            found.append(__import__(name).TransportError)
        except (ImportError, AttributeError):
            pass
    return tuple(found)


class Provider(ABC):
    name: str
    api_key_env: str

    def __init__(self, settings: dict[str, Any]):
        self.settings = settings

    @abstractmethod
    def make_create(self) -> Callable[..., Any]:
        """The real API function, called as ``create(**request)``. Built lazily; needs the key."""

    @abstractmethod
    def build_request(
        self, system: str, messages: list[Any], schema: dict[str, Any], depth: str | None = None
    ) -> dict[str, Any]:
        """``depth`` is the effort / thinking level for this call; None means the default."""

    def request_for_record(self, request: dict[str, Any]) -> dict[str, Any]:
        """A JSON-safe copy of exactly what was sent."""
        return copy.deepcopy(request)

    @abstractmethod
    def interpret(self, response: Any) -> Reply: ...

    @abstractmethod
    def user_message(self, text: str) -> Any: ...

    @abstractmethod
    def assistant_message(self, response: Any) -> Any:
        """The model's turn, replayed in a retry exactly as the API returned it."""

    @abstractmethod
    def is_api_error(self, exc: Exception) -> bool:
        """True for the SDK's own API/network errors, False for our bugs."""

    @abstractmethod
    def transient(self, exc: Exception) -> Transient | None:
        """Is this API error worth another try after a wait? (429, 408, 5xx, 529, connection.)

        None means no: a bad request or a bad key will fail the same way again. The SDKs'
        own retries are switched off, so every wait is ours and is recorded.
        """

    # -- cost (only a provider that is paid from the budget overrides these) --
    def estimate_cost(self, request: dict[str, Any]) -> float | None:
        """The most this request could cost, in US dollars. None: not paid from the budget."""
        return None

    def cost_of_error(self, exc: Exception) -> float | None:
        """What a failed call cost. None: not known (it may have been charged)."""
        return None


# --- Anthropic ----------------------------------------------------------------------------

# Keywords the Anthropic structured-output API does not accept. Our validators enforce
# these limits instead (the schema descriptions tell the model about them).
ANTHROPIC_UNSUPPORTED = frozenset({
    "minItems", "maxItems", "uniqueItems", "minLength", "maxLength", "minimum", "maximum",
    "exclusiveMinimum", "exclusiveMaximum", "multipleOf", "pattern",
})


def to_wire_schema(schema: Any) -> Any:
    """Copy of a JSON Schema without the keywords the Anthropic API does not support."""
    if isinstance(schema, dict):
        return {k: to_wire_schema(v) for k, v in schema.items() if k not in ANTHROPIC_UNSUPPORTED}
    if isinstance(schema, list):
        return [to_wire_schema(v) for v in schema]
    return schema


def content_blocks_as_params(content: list[Any]) -> list[dict[str, Any]]:
    """Response content blocks as request params, unchanged (thinking blocks must not be edited)."""
    return [
        b.model_dump(mode="json", exclude_none=True) if hasattr(b, "model_dump") else dict(b)
        for b in content
    ]


class AnthropicProvider(Provider):
    name = "anthropic"
    api_key_env = "ANTHROPIC_API_KEY"

    def make_create(self) -> Callable[..., Any]:
        load_env()
        import anthropic

        return anthropic.Anthropic(max_retries=0).messages.create  # our own retries are recorded

    def build_request(
        self, system: str, messages: list[Any], schema: dict[str, Any], depth: str | None = None
    ) -> dict[str, Any]:
        s = self.settings
        return {
            "model": s["model"],
            "max_tokens": s["max_tokens"],
            "system": system,
            "messages": messages,
            "output_config": {
                "effort": depth or s["effort"],
                "format": {"type": "json_schema", "schema": to_wire_schema(schema)},
            },
        }

    def interpret(self, response: Any) -> Reply:
        stop = getattr(response, "stop_reason", None)
        texts = [b.text for b in response.content if getattr(b, "type", None) == "text"]
        usage = response.usage

        def n(name: str) -> int:
            return int(getattr(usage, name, 0) or 0)

        if stop == "end_turn":
            outcome: Outcome = "ok"
        elif stop in ("refusal", "max_tokens", "schema_enforcement_failed"):
            outcome = stop  # type: ignore[assignment]
        else:
            outcome = "other_stop"
        return Reply(
            text=texts[-1] if texts else None,
            stop_reason=stop,
            outcome=outcome,
            model=getattr(response, "model", self.settings["model"]),
            request_id=getattr(response, "_request_id", None) or getattr(response, "id", None),
            raw=response.model_dump(mode="json"),
            input_tokens=n("input_tokens"),
            output_tokens=n("output_tokens"),
            cache_read_input_tokens=n("cache_read_input_tokens"),
            cache_creation_input_tokens=n("cache_creation_input_tokens"),
            problem=None if outcome == "ok" else f"the model stopped with stop_reason {stop!r}",
        )

    def user_message(self, text: str) -> dict[str, Any]:
        return {"role": "user", "content": text}

    def assistant_message(self, response: Any) -> dict[str, Any]:
        return {"role": "assistant", "content": content_blocks_as_params(response.content)}

    def is_api_error(self, exc: Exception) -> bool:
        return type(exc).__module__.split(".")[0] == "anthropic"

    def transient(self, exc: Exception) -> Transient | None:
        import anthropic

        if isinstance(exc, anthropic.APIConnectionError):  # includes timeouts
            return Transient(None)
        if isinstance(exc, anthropic.APIStatusError) and exc.status_code in RETRYABLE_STATUS:
            return Transient(exc.status_code, _retry_after(getattr(exc.response, "headers", None)))
        return None


# --- Gemini -------------------------------------------------------------------------------

# The only JSON Schema keywords Gemini's `response_json_schema` accepts (from the google-genai
# SDK docs). minItems/maxItems ARE supported, unlike Anthropic. Our validators still enforce
# every limit. Unsupported keywords are dropped; a `$ref` node keeps only `$` keywords.
GEMINI_SCHEMA_KEYS = frozenset({
    "$id", "$defs", "$ref", "$anchor", "type", "format", "title", "description", "enum", "items",
    "prefixItems", "minItems", "maxItems", "minimum", "maximum", "anyOf", "oneOf", "properties",
    "additionalProperties", "required", "propertyOrdering",
})
_NAME_MAPS = ("properties", "$defs")  # values are {name: schema}: names are not keywords
_SCHEMA_LISTS = ("anyOf", "oneOf", "prefixItems")
_SCHEMA_VALUES = ("items", "additionalProperties")

# Finish reasons that mean the model (or a filter) declined to answer. Everything not listed
# here and not STOP / MAX_TOKENS (LANGUAGE, OTHER, MALFORMED_*, MISSING_THOUGHT_SIGNATURE,
# ESCALATION, CONTINUATION, anything new...) is "other_stop". All of them fail the attempt.
GEMINI_REFUSAL_REASONS = frozenset({
    "SAFETY", "RECITATION", "BLOCKLIST", "PROHIBITED_CONTENT", "SPII", "MODEL_ARMOR",
    "IMAGE_SAFETY", "IMAGE_PROHIBITED_CONTENT", "IMAGE_RECITATION",
})


def to_gemini_schema(node: Any) -> Any:
    """Copy of a JSON Schema reduced to the keywords Gemini supports."""
    if isinstance(node, list):
        return [to_gemini_schema(v) for v in node]
    if not isinstance(node, dict):
        return node
    if "$ref" in node:
        return {k: v for k, v in node.items() if k.startswith("$")}
    out: dict[str, Any] = {}
    for key, value in node.items():
        if key not in GEMINI_SCHEMA_KEYS:
            continue
        if key in _NAME_MAPS and isinstance(value, dict):
            out[key] = {name: to_gemini_schema(sub) for name, sub in value.items()}
        elif key in _SCHEMA_LISTS and isinstance(value, list):
            out[key] = [to_gemini_schema(v) for v in value]
        elif key in _SCHEMA_VALUES and isinstance(value, dict):
            out[key] = to_gemini_schema(value)
        else:
            out[key] = copy.deepcopy(value)
    return out


def map_gemini_finish(finish_reason: str | None) -> Outcome:
    if finish_reason == "STOP":
        return "ok"
    if finish_reason == "MAX_TOKENS":
        return "max_tokens"
    if finish_reason in GEMINI_REFUSAL_REASONS:
        return "refusal"
    return "other_stop"


REQUEST_TIMEOUT_MS = 300_000  # high thinking can take minutes
NETWORK_ATTEMPTS = 1  # one attempt: retries are ours (llm.py), so each one is recorded


class GeminiProvider(Provider):
    name = "gemini"
    api_key_env = "GEMINI_API_KEY"

    def make_create(self) -> Callable[..., Any]:
        import os

        load_env()
        key = os.environ.get(self.api_key_env)
        if not key:
            raise RuntimeError(f"{self.api_key_env} is not set (.env or environment)")
        from google import genai
        from google.genai import types

        # Keep a reference: a genai.Client closes its HTTP client when garbage-collected, and
        # returning only the bound method would let that happen before the first request.
        self._client = genai.Client(
            api_key=key,
            http_options=types.HttpOptions(
                timeout=REQUEST_TIMEOUT_MS,
                retry_options=types.HttpRetryOptions(attempts=NETWORK_ATTEMPTS),
            ),
        )
        return self._client.models.generate_content

    def build_request(
        self, system: str, messages: list[Any], schema: dict[str, Any], depth: str | None = None
    ) -> dict[str, Any]:
        from google.genai import types

        s = self.settings
        # No temperature, top_p or top_k: left at the model default on purpose.
        config = types.GenerateContentConfig(
            system_instruction=system,
            max_output_tokens=s["max_tokens"],
            response_mime_type="application/json",
            response_json_schema=to_gemini_schema(schema),
            thinking_config=types.ThinkingConfig(thinking_level=(depth or s["thinking_level"]).upper()),
        )
        return {"model": s["model"], "contents": messages, "config": config}

    def request_for_record(self, request: dict[str, Any]) -> dict[str, Any]:
        def dump(obj: Any) -> Any:
            return obj.model_dump(mode="json", exclude_none=True) if hasattr(obj, "model_dump") else copy.deepcopy(obj)

        return {
            "model": request["model"],
            "contents": [dump(c) for c in request["contents"]],
            "config": dump(request["config"]),
        }

    def interpret(self, response: Any) -> Reply:
        candidates = response.candidates or []
        cand = candidates[0] if candidates else None
        problem = None
        if cand is None:
            block = getattr(response.prompt_feedback, "block_reason", None) if response.prompt_feedback else None
            if block:
                stop = f"PROMPT_BLOCKED:{getattr(block, 'value', block)}"
                outcome: Outcome = "refusal"
                problem = f"the prompt was blocked ({stop})"
            else:
                stop, outcome = None, "other_stop"
                problem = "the response had no candidates"
        else:
            fr = cand.finish_reason
            stop = getattr(fr, "value", fr) if fr is not None else None
            outcome = map_gemini_finish(stop)
            if outcome != "ok":
                problem = f"the model stopped with finish_reason {stop!r}"
                if cand.finish_message:
                    problem += f" ({cand.finish_message})"
        parts = cand.content.parts if cand is not None and cand.content and cand.content.parts else []
        text = "".join(p.text for p in parts if p.text and not p.thought) or None
        um = response.usage_metadata

        def n(name: str) -> int:
            return int(getattr(um, name, 0) or 0) if um is not None else 0

        return Reply(
            text=text,
            stop_reason=stop,
            outcome=outcome,
            model=response.model_version or self.settings["model"],
            request_id=response.response_id,
            raw=response.model_dump(
                mode="json", exclude_none=True,
                exclude={"sdk_http_response", "automatic_function_calling_history", "parsed"},
            ),
            input_tokens=n("prompt_token_count"),
            output_tokens=n("candidates_token_count"),
            thinking_tokens=n("thoughts_token_count"),
            cache_read_input_tokens=n("cached_content_token_count"),
            problem=problem,
        )

    def user_message(self, text: str) -> Any:
        from google.genai import types

        return types.Content(role="user", parts=[types.Part(text=text)])

    def assistant_message(self, response: Any) -> Any:
        """The model's own Content, unchanged, so any thought signatures go back as received."""
        from google.genai import types

        cands = response.candidates or []
        content = cands[0].content if cands else None
        if content is not None and content.parts:
            return content if content.role else content.model_copy(update={"role": "model"})
        return types.Content(role="model", parts=[types.Part(text=self.interpret(response).text or "")])

    def is_api_error(self, exc: Exception) -> bool:
        from google.genai import errors

        return isinstance(exc, (errors.APIError, *_transport_errors()))

    def transient(self, exc: Exception) -> Transient | None:
        from google.genai import errors

        if isinstance(exc, _transport_errors()):  # connection reset, timeout, ...
            return Transient(None)
        if isinstance(exc, errors.APIError) and exc.code in RETRYABLE_STATUS:
            response = getattr(exc, "response", None)
            return Transient(exc.code, _retry_after(getattr(response, "headers", None)))
        return None


# --- OpenRouter ---------------------------------------------------------------------------
#
# Chat Completions over plain HTTP (docs read 2026-12-28: structured outputs, reasoning tokens,
# usage accounting, provider routing, errors). One model per request, never a list of models, so
# OpenRouter cannot answer with another model. It may pick another host for the same model; the
# host is recorded.

OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"

# Errors that mean "declined" or "cut off": a failed attempt, like Gemini's SAFETY or MAX_TOKENS.
OPENROUTER_REFUSAL_TYPES = frozenset({"refusal", "content_policy_violation"})
OPENROUTER_LENGTH_TYPES = frozenset({"max_tokens_exceeded"})
OPENROUTER_FINISH: dict[str, Outcome] = {"stop": "ok", "length": "max_tokens", "content_filter": "refusal"}


class OpenRouterError(Exception):
    """An error OpenRouter reported, with an HTTP error status or inside a 200 body."""

    def __init__(self, status: int | None, message: str, *, error_type: str | None = None,
                 limit_source: str | None = None, retry_after_s: float | None = None,
                 cost_usd: float | None = None):
        super().__init__(f"{status} {error_type or 'error'}: {message}")
        self.status, self.error_type, self.limit_source = status, error_type, limit_source
        self.retry_after_s, self.cost_usd = retry_after_s, cost_usd


def _openrouter_error(body: dict[str, Any]) -> dict[str, Any] | None:
    """The error in a body: at the top level, or on the first choice next to partial content."""
    choices = body.get("choices") or [{}]
    err = body.get("error") or (choices[0] or {}).get("error")
    if err is None:
        return None
    return err if isinstance(err, dict) else {"message": str(err)}


def _openrouter_declined(err: dict[str, Any]) -> Outcome | None:
    """"refusal" or "max_tokens" if this error is really the model's or a filter's answer."""
    meta = err.get("metadata") or {}
    kind = meta.get("error_type")
    if kind in OPENROUTER_REFUSAL_TYPES or "flagged_input" in meta:  # the last: a moderation 403
        return "refusal"
    return "max_tokens" if kind in OPENROUTER_LENGTH_TYPES else None


def openrouter_check(status: int, headers: Any, body: Any) -> dict[str, Any]:
    """The response body, or ``OpenRouterError``. A refusal or cut-off comes back as a body."""
    if not isinstance(body, dict):
        raise OpenRouterError(status if status >= 400 else 502, "the reply was not a JSON object",
                              retry_after_s=_retry_after(headers))
    err = _openrouter_error(body)
    if err is None and status < 400:
        return body
    err = err or {"message": "no error details"}
    if _openrouter_declined(err):
        return body
    meta = err.get("metadata") or {}
    code = err.get("code")
    raise OpenRouterError(
        code if isinstance(code, int) else status if status >= 400 else 502,
        str(err.get("message")), error_type=meta.get("error_type"), limit_source=meta.get("limit_source"),
        retry_after_s=_retry_after(headers), cost_usd=(body.get("usage") or {}).get("cost"),
    )


class OpenRouterProvider(Provider):
    name = "openrouter"
    api_key_env = "OPENROUTER_API_KEY"

    def make_create(self, transport: Any = None) -> Callable[..., Any]:
        import os

        import httpx

        load_env()
        key = os.environ.get(self.api_key_env)
        if not key:
            raise RuntimeError(f"{self.api_key_env} is not set (.env or environment)")
        # httpx has no retries of its own here: every wait is ours (llm.py) and is recorded.
        http = httpx.Client(timeout=REQUEST_TIMEOUT_MS / 1000, transport=transport,
                            headers={"Authorization": f"Bearer {key}"})

        def create(**request: Any) -> dict[str, Any]:
            response = http.post(OPENROUTER_URL, json=request)
            try:
                body = response.json()
            except ValueError:
                body = None
            return openrouter_check(response.status_code, response.headers, body)

        return create

    def build_request(
        self, system: str, messages: list[Any], schema: dict[str, Any], depth: str | None = None
    ) -> dict[str, Any]:
        s = self.settings
        return {
            "model": s["model"],
            "messages": [{"role": "system", "content": system}, *messages],
            "max_tokens": s["max_tokens"],
            "reasoning": {"effort": depth or s["reasoning_effort"]},
            "response_format": {
                "type": "json_schema",
                # The same reduced schema for every model: strict modes differ in what they accept.
                "json_schema": {"name": "tribunal_output", "strict": True, "schema": to_wire_schema(schema)},
            },
            "provider": {
                "require_parameters": True,  # only hosts that support the schema and the reasoning setting
                # never a host dearer than the price in config, so the cost estimate holds
                "max_price": {"prompt": s["price_in"], "completion": s["price_out"]},
                # the pinned host and no other: if it is down, the call fails and is recorded
                **({"only": [s["host"]], "allow_fallbacks": False} if s.get("host") else {}),
            },
        }

    def estimate_cost(self, request: dict[str, Any]) -> float:
        size = len(json.dumps(request, ensure_ascii=False).encode("utf-8"))
        return estimate_usd(size, request["max_tokens"], self.settings["price_in"], self.settings["price_out"])

    def cost_of_error(self, exc: Exception) -> float | None:
        import httpx

        if isinstance(exc, (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout)):
            return 0.0  # the request never left
        if isinstance(exc, OpenRouterError):
            if exc.cost_usd is not None:
                return exc.cost_usd
            # Turned away before a model ran. After a timeout or a broken answer it may have run.
            return None if exc.status in (408, 502, 504, 524) else 0.0
        return None

    def interpret(self, response: dict[str, Any]) -> Reply:
        choices = response.get("choices") or []
        choice = choices[0] if choices else {}
        message = choice.get("message") or {}
        finish, native = choice.get("finish_reason"), choice.get("native_finish_reason")
        text = message.get("content") or None
        err = _openrouter_error(response)
        problem = None
        if err is not None:
            outcome: Outcome = _openrouter_declined(err) or "other_stop"
            finish = finish or (err.get("metadata") or {}).get("error_type") or "error"
            problem = f"OpenRouter reported {finish!r}: {err.get('message')}"
        elif not choices:
            outcome, problem = "other_stop", "the response had no choices"
        elif message.get("refusal"):
            outcome, problem = "refusal", f"the model refused: {message['refusal']}"
        else:
            outcome = OPENROUTER_FINISH.get(finish or "", "other_stop")
            if outcome != "ok":
                problem = f"the model stopped with finish_reason {finish!r} (native: {native!r})"
            elif text is None:
                outcome, problem = "other_stop", "the model stopped normally but the reply was empty"
        usage = response.get("usage") or {}
        reasoning = int((usage.get("completion_tokens_details") or {}).get("reasoning_tokens") or 0)
        completion = int(usage.get("completion_tokens") or 0)
        prompt = usage.get("prompt_tokens_details") or {}
        cost = usage.get("cost")
        return Reply(
            text=text,
            stop_reason=finish,
            outcome=outcome,
            model=response.get("model") or self.settings["model"],
            request_id=response.get("id"),
            raw=copy.deepcopy(response),
            input_tokens=int(usage.get("prompt_tokens") or 0),
            output_tokens=max(0, completion - reasoning),  # completion_tokens includes the reasoning
            thinking_tokens=reasoning,
            cache_read_input_tokens=int(prompt.get("cached_tokens") or 0),
            cache_creation_input_tokens=int(prompt.get("cache_write_tokens") or 0),
            problem=problem,
            cost_usd=float(cost) if cost is not None else None,
            host=response.get("provider"),
        )

    def user_message(self, text: str) -> dict[str, Any]:
        return {"role": "user", "content": text}

    def assistant_message(self, response: dict[str, Any]) -> dict[str, Any]:
        """The model's turn with its reasoning unchanged: the full blocks, else the plain string."""
        message = response["choices"][0]["message"]
        out = {"role": "assistant", "content": message.get("content") or ""}
        for key in ("reasoning_details", "reasoning"):
            if message.get(key):
                out[key] = copy.deepcopy(message[key])
                break
        return out

    def is_api_error(self, exc: Exception) -> bool:
        return isinstance(exc, (OpenRouterError, *_transport_errors()))

    def transient(self, exc: Exception) -> Transient | None:
        if isinstance(exc, _transport_errors()):
            return Transient(None)
        if isinstance(exc, OpenRouterError):
            in_flight = exc.status == 402 and exc.limit_source == "openrouter_in_flight_budget"
            if exc.status in RETRYABLE_STATUS or in_flight:  # any other 402 means no credits: stop
                return Transient(exc.status, exc.retry_after_s)
        return None


PROVIDERS: dict[str, type[Provider]] = {
    "gemini": GeminiProvider, "anthropic": AnthropicProvider, "openrouter": OpenRouterProvider,
}


def get_provider(settings: dict[str, Any]) -> Provider:
    name = settings["provider"]
    if name not in PROVIDERS:
        raise ValueError(f"unknown provider {name!r}; known: {', '.join(PROVIDERS)}")
    return PROVIDERS[name](settings)
