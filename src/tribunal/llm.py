"""One thin wrapper around the LLM provider (Gemini, OpenRouter or Anthropic, chosen in config).

* Provider, model, thinking setting, max tokens and retry count come from the roster in
  config.yaml (``config.roster``), one entry per agent. There is no temperature: it is left at the model default.
* The API key is read from GEMINI_API_KEY, OPENROUTER_API_KEY or ANTHROPIC_API_KEY (.env
  locally, Streamlit secrets when deployed). Everything provider-specific lives in ``providers.py``.
* Structured output: the Session 2 JSON Schema is sent in the provider's own format.
* Every call returns a ``CallRecord`` with everything needed for the audit trail.
* The API call is one injectable function (``create``), so tests use a fake and
  never touch the network.
* Concurrency: the graph gives every node its own ``LLMClient`` (see ``graph.py``), so
  nothing is shared between threads. A client shared anyway is safe: the lazy build of the
  API function is locked, and ``call`` / ``generate`` keep their state in local variables.
"""
from __future__ import annotations

import json
import random
import threading
import time
from datetime import datetime, timezone
from typing import Any, Callable

from pydantic import BaseModel, ValidationError

from tribunal.config import DEFAULT_VERSION, llm_settings, roster
from tribunal.providers import (  # noqa: F401  (re-exported for callers and tests)
    ANTHROPIC_UNSUPPORTED as UNSUPPORTED_SCHEMA_KEYS,
    Outcome,
    Provider,
    content_blocks_as_params,
    get_provider,
    to_wire_schema,
)
from tribunal.validators import format_validation_error


class CallRecord(BaseModel):
    """One request/response pair, saved to the run record."""

    agent: str | None
    provider: str  # "gemini", "openrouter" or "anthropic"
    attempt: int  # 1 = first try
    request: dict[str, Any]  # exactly what was sent (provider format), JSON-safe
    response: dict[str, Any] | None  # raw API response (JSON-safe), None if the call failed
    stop_reason: str | None
    text: str | None  # the model's reply text
    parsed: dict[str, Any] | None = None  # validated output (None unless outcome == "ok")
    validation_error: str | None = None  # the message sent back on a retry, or the stop problem
    outcome: Outcome
    input_tokens: int = 0
    output_tokens: int = 0
    thinking_tokens: int = 0  # reported apart (Gemini, OpenRouter); on Anthropic they are inside output_tokens
    cache_read_input_tokens: int = 0
    cache_creation_input_tokens: int = 0
    latency_s: float
    model: str  # the model that answered (from the response; the requested one on API error)
    timestamp: str  # UTC, ISO 8601, when the request started
    request_id: str | None = None
    host: str | None = None  # OpenRouter: the company that served the model
    cost_usd: float | None = None  # what this call cost; None if the provider does not report a cost
    # 429 / 5xx / connection waits inside this one call, apart from validation retries (attempt)
    rate_limit_retries: int = 0
    rate_limit_events: list[dict[str, Any]] = []  # one per wait: status, error, wait_s


class _NotAnObject(Exception):
    pass


class StructuredOutputFailed(Exception):
    """No valid output after all attempts. Carries every CallRecord so it can be saved."""

    def __init__(self, message: str, records: list[CallRecord]):
        super().__init__(message)
        self.records = records


class LLMClient:
    def __init__(
        self,
        settings: dict[str, Any] | None = None,
        create: Callable[..., Any] | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ):
        self.settings = settings if settings is not None else llm_settings()
        self.provider: Provider = get_provider(self.settings)
        self._create = create
        self._sleep = sleep  # tests pass a fake, so backoff never really waits
        self._create_lock = threading.Lock()  # the lazy build below must happen once, not once per thread

    def depth_for(self, role: str | None) -> str | None:
        """Effort / thinking level for a role ("advocates", "judges"); None = the default."""
        return (self.settings.get("role_depth") or {}).get(role) if role else None

    # -- the one place the network is touched ---------------------------------
    def _api_create(self) -> Callable[..., Any]:
        if self._create is None:
            with self._create_lock:
                if self._create is None:
                    self._create = self.provider.make_create()
        return self._create

    def call(
        self,
        *,
        system: str,
        messages: list[Any],
        schema: dict[str, Any],
        agent: str | None = None,
        attempt: int = 1,
        role: str | None = None,
    ) -> tuple[Any | None, CallRecord]:
        """One API call. Returns (response, record); ``response`` is None on an API error.

        The record has outcome "ok" only if the model stopped normally; whether its text
        is valid output is decided by the caller.
        """
        params = self.provider.build_request(system, messages, schema, depth=self.depth_for(role))
        sent = self.provider.request_for_record(params)  # messages grow later: keep what was sent
        started = datetime.now(timezone.utc).isoformat()
        events = []
        max_waits = self.settings.get("max_rate_limit_retries", 0)
        while True:
            t0 = time.perf_counter()
            try:
                response = self._api_create()(**params)
                break
            except Exception as exc:  # noqa: BLE001 - the SDK's own retries are switched off
                if not self.provider.is_api_error(exc):
                    raise
                transient = self.provider.transient(exc)
                if transient is not None and len(events) < max_waits:
                    wait = self._backoff(len(events), transient.retry_after_s)
                    events.append({"status": transient.status, "error": f"{type(exc).__name__}: {exc}"[:300],
                                   "wait_s": round(wait, 3)})
                    self._sleep(wait)
                    continue
                return None, CallRecord(
                    agent=agent, provider=self.provider.name, attempt=attempt, request=sent,
                    response=None, stop_reason=None, text=None,
                    validation_error=f"{type(exc).__name__}: {exc}", outcome="api_error",
                    latency_s=time.perf_counter() - t0, model=self.settings["model"], timestamp=started,
                    rate_limit_retries=len(events), rate_limit_events=events,
                )
        latency = time.perf_counter() - t0
        reply = self.provider.interpret(response)
        return response, CallRecord(
            agent=agent,
            provider=self.provider.name,
            attempt=attempt,
            request=sent,
            response=reply.raw,
            stop_reason=reply.stop_reason,
            text=reply.text,
            outcome=reply.outcome,
            validation_error=reply.problem,
            input_tokens=reply.input_tokens,
            output_tokens=reply.output_tokens,
            thinking_tokens=reply.thinking_tokens,
            cache_read_input_tokens=reply.cache_read_input_tokens,
            cache_creation_input_tokens=reply.cache_creation_input_tokens,
            latency_s=latency,
            model=reply.model,
            timestamp=started,
            request_id=reply.request_id,
            host=reply.host,
            cost_usd=reply.cost_usd,
            rate_limit_retries=len(events),
            rate_limit_events=events,
        )

    def _backoff(self, n: int, retry_after_s: float | None) -> float:
        """Seconds to wait before wait number n (0-based): base * 2^n with jitter, capped."""
        base, cap = self.settings["backoff_base_s"], self.settings["backoff_max_s"]
        wait = min(cap, base * 2 ** n) * random.uniform(0.5, 1.0)
        if retry_after_s is not None:  # the server asked for this long: never come back sooner
            wait = max(wait, min(retry_after_s, cap))
        return wait

    def generate(
        self,
        *,
        agent: str,
        system: str,
        user: str,
        schema: dict[str, Any],
        validate: Callable[[dict[str, Any]], BaseModel],
        role: str | None = None,
    ) -> tuple[BaseModel, list[CallRecord]]:
        """Call the model until its output validates (FR4).

        ``validate`` turns the model's JSON object into a validated model and raises
        ``pydantic.ValidationError`` if it is not valid. On invalid output the Session 2
        error message is sent back as a new user turn after the model's own reply, and the
        model tries again, up to ``max_validation_retries`` more times (so at most 1 + retries
        calls). A refusal / block, ``max_tokens`` or other abnormal stop fails the attempt:
        that reply is discarded and the same messages are sent again. An API error (after
        the SDK's own network retries) ends the run at once. When attempts run out,
        ``StructuredOutputFailed`` is raised with every CallRecord.
        """
        retries = self.settings["max_validation_retries"]
        messages: list[Any] = [self.provider.user_message(user)]
        records: list[CallRecord] = []
        for attempt in range(1, retries + 2):
            response, record = self.call(
                system=system, messages=messages, schema=schema, agent=agent, attempt=attempt, role=role
            )
            records.append(record)
            if record.outcome == "api_error":
                raise StructuredOutputFailed(
                    f"{agent}: the API call failed: {record.validation_error}", records
                )
            if record.outcome != "ok":
                continue  # discard the reply, ask again with the same messages
            error = None
            try:
                raw = json.loads(record.text or "")
                if not isinstance(raw, dict):
                    raise _NotAnObject
                parsed = validate(raw)
            except json.JSONDecodeError as exc:
                error = (
                    f"Your output was not valid JSON ({exc.msg}, position {exc.pos}). "
                    "Reply with one JSON object that follows the schema."
                )
            except _NotAnObject:
                error = "Your output must be a JSON object, not a list or a single value."
            except ValidationError as exc:
                error = format_validation_error(exc)
            else:
                record.parsed = parsed.model_dump(mode="json")
                return parsed, records
            record.outcome = "invalid"
            record.validation_error = error
            messages = messages + [
                self.provider.assistant_message(response),
                self.provider.user_message(error),
            ]
        last = records[-1]
        raise StructuredOutputFailed(
            f"{agent}: no valid output after {len(records)} attempts; "
            f"last problem: {last.validation_error}",
            records,
        )


def roster_factory(version: str = DEFAULT_VERSION) -> Callable[[str], LLMClient]:
    """slug -> a new client for the model that plays that role in this version."""
    return lambda slug: LLMClient(roster(version)[slug])
