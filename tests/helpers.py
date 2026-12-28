"""Fakes for the LLM API. No network."""
from __future__ import annotations

import json
from typing import Any

from anthropic.types import Message, TextBlock, Usage

SETTINGS = {
    "provider": "anthropic",
    "model": "claude-sonnet-5-5",
    "effort": "high",
    "max_tokens": 16000,
    "max_validation_retries": 2,
}


def make_message(
    text: str | dict | None,
    *,
    stop_reason: str = "end_turn",
    input_tokens: int = 100,
    output_tokens: int = 50,
    model: str = "claude-sonnet-5-5",
    msg_id: str = "msg_test",
) -> Message:
    if isinstance(text, dict):
        text = json.dumps(text)
    content = [TextBlock(type="text", text=text)] if text is not None else []
    return Message.construct(
        id=msg_id, content=content, model=model, role="assistant", stop_reason=stop_reason,
        stop_sequence=None, type="message",
        usage=Usage(input_tokens=input_tokens, output_tokens=output_tokens),
    )


class FakeCreate:
    """Stands in for ``anthropic.Anthropic().messages.create``: replays replies, records requests."""

    def __init__(self, replies: list[Any]):
        self.replies = list(replies)
        self.requests: list[dict[str, Any]] = []

    def __call__(self, **kwargs: Any) -> Any:
        import copy

        self.requests.append(copy.deepcopy(kwargs))
        if not self.replies:
            raise AssertionError("the fake API was called more times than expected")
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


# --- Gemini fakes -------------------------------------------------------------------------

RATE = {"max_rate_limit_retries": 4, "backoff_base_s": 2, "backoff_max_s": 30}

GEMINI_SETTINGS = {
    "provider": "gemini",
    "model": "gemini-3.8-flash",
    "thinking_level": "high",
    "max_tokens": 16000,
    "max_validation_retries": 2,
}


def make_gemini_response(
    text: str | dict | None,
    *,
    finish_reason: str | None = "STOP",
    prompt_tokens: int = 100,
    candidate_tokens: int = 50,
    thoughts_tokens: int | None = 20,
    model_version: str = "gemini-3.8-flash",
    response_id: str = "resp_test",
    parts: list | None = None,
    block_reason: str | None = None,
    no_candidates: bool = False,
):
    from google.genai import types

    if isinstance(text, dict):
        text = json.dumps(text)
    if parts is None:
        parts = [types.Part(text=text)] if text is not None else []
    candidates = None
    if not no_candidates:
        candidates = [types.Candidate(
            content=types.Content(role="model", parts=parts) if parts else None,
            finish_reason=finish_reason,
        )]
    return types.GenerateContentResponse(
        candidates=candidates,
        usage_metadata=types.GenerateContentResponseUsageMetadata(
            prompt_token_count=prompt_tokens,
            candidates_token_count=candidate_tokens,
            thoughts_token_count=thoughts_tokens,
            total_token_count=prompt_tokens + candidate_tokens + (thoughts_tokens or 0),
        ),
        prompt_feedback=types.GenerateContentResponsePromptFeedback(block_reason=block_reason) if block_reason else None,
        model_version=model_version,
        response_id=response_id,
    )


# --- OpenRouter fakes ---------------------------------------------------------------------

OPENROUTER_SETTINGS = {
    "provider": "openrouter",
    "model": "vendor-a/model-a",
    "reasoning_effort": "high",
    "max_tokens": 16000,
    "max_validation_retries": 2,
    "price_in": 1.0,
    "price_out": 5.0,
}


def make_openrouter_body(text=None, *, finish_reason: str | None = "stop", prompt_tokens: int = 100,
                         output_tokens: int = 50, reasoning_tokens: int = 0, model: str = "vendor-a/model-a",
                         cost: float | None = 0.001, message: dict | None = None, **top) -> dict:
    """A Chat Completions body as OpenRouter documents it: completion_tokens includes the reasoning."""
    if isinstance(text, dict):
        text = json.dumps(text)
    return {
        "id": "gen-test", "model": model, "provider": "HostCo", "object": "chat.completion",
        "choices": [{"index": 0, "finish_reason": finish_reason, "native_finish_reason": finish_reason,
                     "message": {"role": "assistant", "content": text, **(message or {})}}],
        "usage": {"prompt_tokens": prompt_tokens, "completion_tokens": output_tokens + reasoning_tokens,
                  "total_tokens": prompt_tokens + output_tokens + reasoning_tokens,
                  "completion_tokens_details": {"reasoning_tokens": reasoning_tokens},
                  "prompt_tokens_details": {"cached_tokens": 0}, "cost": cost},
        **top,
    }


# --- one kit per provider, so the same tests run against both ----------------------------

class Kit:
    """Builds fake replies and reads sent requests for one provider."""

    def __init__(self, name: str, settings: dict):
        self.name = name
        self.settings = settings

    def reply(self, text=None, *, stop: str = "ok", input_tokens: int = 100, output_tokens: int = 50,
              thinking_tokens: int = 0, model: str | None = None):
        if self.name == "anthropic":
            reason = {"ok": "end_turn", "refusal": "refusal", "max_tokens": "max_tokens", "other": "pause_turn"}[stop]
            return make_message(text, stop_reason=reason, input_tokens=input_tokens, output_tokens=output_tokens,
                                model=model or self.settings["model"])
        if self.name == "openrouter":
            reason = {"ok": "stop", "refusal": "content_filter", "max_tokens": "length", "other": "error"}[stop]
            return make_openrouter_body(text, finish_reason=reason, prompt_tokens=input_tokens, output_tokens=output_tokens,
                                        reasoning_tokens=thinking_tokens, model=model or self.settings["model"])
        reason = {"ok": "STOP", "refusal": "SAFETY", "max_tokens": "MAX_TOKENS", "other": "OTHER"}[stop]
        return make_gemini_response(text, finish_reason=reason, prompt_tokens=input_tokens,
                                    candidate_tokens=output_tokens, thoughts_tokens=thinking_tokens,
                                    model_version=model or self.settings["model"])

    def turns(self, request: dict) -> list[tuple[str, str]]:
        """The conversation sent, as [(role, text)] with roles 'user' / 'assistant'."""
        out = []
        if self.name == "anthropic":
            for m in request["messages"]:
                c = m["content"]
                text = c if isinstance(c, str) else "".join(b.get("text", "") for b in c)
                out.append((m["role"], text))
        elif self.name == "openrouter":
            out = [(m["role"], m["content"]) for m in request["messages"] if m["role"] != "system"]
        else:
            for c in request["contents"]:
                role = "assistant" if c.role == "model" else c.role
                out.append((role, "".join(p.text or "" for p in c.parts)))
        return out

    def system_of(self, request: dict) -> str:
        if self.name == "openrouter":
            return request["messages"][0]["content"]
        return request["system"] if self.name == "anthropic" else request["config"].system_instruction

    def settings_with(self, **overrides) -> dict:
        return {**self.settings, **overrides}

    # -- reading what was sent, the same way for both providers --
    @property
    def depth_key(self) -> str:
        return {"anthropic": "effort", "gemini": "thinking_level", "openrouter": "reasoning_effort"}[self.name]

    def model_of(self, request: dict) -> str:
        return request["model"]

    def max_tokens_of(self, request: dict) -> int:
        return request["config"].max_output_tokens if self.name == "gemini" else request["max_tokens"]

    def depth_of(self, request: dict) -> str:
        if self.name == "anthropic":
            return request["output_config"]["effort"]
        if self.name == "openrouter":
            return request["reasoning"]["effort"]
        return request["config"].thinking_config.thinking_level.value.lower()

    def sampling_of(self, request: dict) -> set[str]:
        names = {"temperature", "top_p", "top_k"}
        if self.name != "gemini":
            return names & set(request)
        return {n for n in names if getattr(request["config"], n) is not None}

    def schema_of(self, request: dict) -> dict:
        if self.name == "anthropic":
            return request["output_config"]["format"]["schema"]
        if self.name == "openrouter":
            return request["response_format"]["json_schema"]["schema"]
        return request["config"].response_json_schema

    def everything(self, request: dict) -> str:
        """All the text in a request: system prompt and every turn."""
        return self.system_of(request) + "\n" + "\n".join(t for _, t in self.turns(request))

    def api_error(self) -> Exception:
        if self.name == "anthropic":
            import anthropic
            import httpx2 as httpx

            return anthropic.APIConnectionError(request=httpx.Request("POST", "https://api.anthropic.com"))
        if self.name == "openrouter":
            import httpx

            return httpx.ConnectError("connection refused")
        from google.genai import errors

        return errors.ServerError(503, {"error": {"message": "unavailable", "status": "UNAVAILABLE"}})


def _status_error(self, code: int, retry_after: str | None = None) -> Exception:
    """An API error with this HTTP status (and Retry-After header) for this provider."""
    import httpx2 as httpx

    headers = {"retry-after": retry_after} if retry_after else {}
    response = httpx.Response(code, headers=headers, request=httpx.Request("POST", "https://api.example"))
    if self.name == "anthropic":
        import anthropic

        return anthropic.APIStatusError("status error", response=response, body=None)
    if self.name == "openrouter":
        from tribunal.providers import OpenRouterError, openrouter_check

        try:
            openrouter_check(code, headers, {"error": {"code": code, "message": "status error"}})
        except OpenRouterError as exc:
            return exc
    from google.genai import errors

    return errors.APIError(code, {"error": {"message": "status error"}}, response)


Kit.status_error = _status_error

ANTHROPIC_KIT = Kit("anthropic", SETTINGS)
GEMINI_KIT = Kit("gemini", GEMINI_SETTINGS)
OPENROUTER_KIT = Kit("openrouter", OPENROUTER_SETTINGS)
KITS = [ANTHROPIC_KIT, GEMINI_KIT, OPENROUTER_KIT]


# --- advocate outputs for judge tests --------------------------------------------------------

def advocate_outputs() -> dict:
    """The 4 parsed advocate outputs, each with a marker in its position so tests can find it."""
    import json
    from pathlib import Path

    from tribunal.assets import ADVOCATE_SLUGS
    from tribunal.schemas import AdvocateOutput

    raw = json.loads((Path(__file__).parent / "fixtures" / "valid_advocate.json").read_text(encoding="utf-8"))
    out = {}
    for slug in ADVOCATE_SLUGS:
        body = {**raw, "position": f"POSITION-MARKER-{slug.upper()} the act was decided on its facts."}
        out[slug] = AdvocateOutput.from_raw(body, slug)
    return out


# --- a fake API for whole trials: replies by agent, with delays, scripted failures, counters ------

class Router:
    """Stands in for the API in graph tests. Thread-safe; works for either provider's ``kit``.

    It reads the prompt to see which agent is asking, then replies with a valid, marked output
    (``MARK-<SLUG>`` in an advocate's position or a judge's main principle). ``script`` maps an
    agent slug to replies to give it first (a raw reply, a dict, or an Exception), in order.
    """

    def __init__(self, kit, *, delay: float = 0.0, script: dict | None = None, variant: str = "", hold=None):
        import json as _json
        from pathlib import Path

        self.kit, self.delay, self.variant = kit, delay, variant
        self.hold = hold  # a threading.Event: every call waits for it to be set (to look at a trial mid-run)
        self.script = {k: list(v) for k, v in (script or {}).items()}
        self.calls: dict[str, int] = {}
        self.requests: list[tuple[str, dict]] = []
        self.active = self.peak = 0
        self._lock = __import__("threading").Lock()
        fx = Path(__file__).parent / "fixtures"
        self.advocate = _json.loads((fx / "valid_advocate.json").read_text(encoding="utf-8"))
        self.judge = _json.loads((fx / "valid_judge.json").read_text(encoding="utf-8"))
        from tribunal.assets import load_all

        a = load_all()
        self.names = {s: x.name for s, x in {**a.advocates, **a.judges}.items()}

    def agent_of(self, request: dict) -> str:
        system = self.kit.system_of(request)
        for slug, name in self.names.items():
            if f"YOUR PROFILE: {name}" in system:
                return slug
        raise AssertionError("a request that is from no known agent")

    def __call__(self, **request):
        import copy
        import time

        slug = self.agent_of(request)
        with self._lock:
            self.calls[slug] = self.calls.get(slug, 0) + 1
            self.requests.append((slug, copy.deepcopy(request)))
            self.active += 1
            self.peak = max(self.peak, self.active)
            scripted = self.script.get(slug, [])
            item = scripted.pop(0) if scripted else None
        try:
            if self.hold is not None:
                self.hold.wait(timeout=60)
            if self.delay:
                time.sleep(self.delay)
        finally:
            with self._lock:
                self.active -= 1
        if isinstance(item, Exception):
            raise item
        if item is not None:
            return self.kit.reply(item, thinking_tokens=7)
        body = copy.deepcopy(self.advocate if slug in ("jon_snow", "tyrion", "daenerys", "grey_worm") else self.judge)
        if slug in ("jon_snow", "tyrion", "daenerys", "grey_worm"):
            body["position"] = f"MARK-{slug.upper()}{self.variant} the killing was decided on its facts."
        else:
            body["main_principle"] = f"MARK-{slug.upper()}{self.variant} a principle from my own profile."
        return self.kit.reply(body, thinking_tokens=7)

    def total_calls(self) -> int:
        return sum(self.calls.values())
