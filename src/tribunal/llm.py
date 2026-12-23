"""One thin wrapper around the LLM provider (Anthropic).

* Provider, model, effort, max tokens and retry count come from config.yaml / env
  vars (``config.llm_settings``). There is no temperature: the API rejects it.
* The API key is read from ANTHROPIC_API_KEY (.env locally, Streamlit secrets later).
* Structured output: the Session 2 JSON Schema goes in ``output_config.format``.
* Every call returns a ``CallRecord`` with everything needed for the audit trail.
* The API call is one injectable function (``create``), so tests use a fake and
  never touch the network.
"""
from __future__ import annotations

import copy
import json
import time
from datetime import datetime, timezone
from typing import Any, Callable, Literal

from pydantic import BaseModel, ValidationError

from tribunal.config import REPO_ROOT, llm_settings
from tribunal.validators import format_validation_error

Outcome = Literal[
    "ok", "invalid", "refusal", "max_tokens", "schema_enforcement_failed", "other_stop", "api_error"
]

# Keywords the structured-output API does not accept. The Session 2 validators
# enforce these limits instead (the schema descriptions tell the model about them).
UNSUPPORTED_SCHEMA_KEYS = frozenset({
    "minItems", "maxItems", "uniqueItems", "minLength", "maxLength", "minimum", "maximum",
    "exclusiveMinimum", "exclusiveMaximum", "multipleOf", "pattern",
})


class CallRecord(BaseModel):
    """One request/response pair, saved to the run record."""

    agent: str | None
    attempt: int  # 1 = first try
    request: dict[str, Any]  # exactly what was sent: model, max_tokens, system, messages, output_config
    response: dict[str, Any] | None  # raw API response (JSON-safe), None if the call failed
    stop_reason: str | None
    text: str | None  # the model's reply text
    parsed: dict[str, Any] | None = None  # validated output (None unless outcome == "ok")
    validation_error: str | None = None  # the message sent back on a retry, or the stop problem
    outcome: Outcome
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_input_tokens: int = 0
    cache_creation_input_tokens: int = 0
    latency_s: float
    model: str  # the model that answered (from the response; the requested one on API error)
    timestamp: str  # UTC, ISO 8601, when the request started
    request_id: str | None = None


class _NotAnObject(Exception):
    pass


class StructuredOutputFailed(Exception):
    """No valid output after all attempts. Carries every CallRecord so it can be saved."""

    def __init__(self, message: str, records: list[CallRecord]):
        super().__init__(message)
        self.records = records


def to_wire_schema(schema: Any) -> Any:
    """Copy of a JSON Schema without the keywords the API does not support."""
    if isinstance(schema, dict):
        return {
            k: to_wire_schema(v)
            for k, v in schema.items()
            if k not in UNSUPPORTED_SCHEMA_KEYS
        }
    if isinstance(schema, list):
        return [to_wire_schema(v) for v in schema]
    return schema


def content_blocks_as_params(content: list[Any]) -> list[dict[str, Any]]:
    """Response content blocks as request params, unchanged (thinking blocks must not be edited)."""
    return [b.model_dump(mode="json", exclude_none=True) if hasattr(b, "model_dump") else dict(b) for b in content]


def _usage(response: Any, name: str) -> int:
    return int(getattr(response.usage, name, 0) or 0)


def _last_text(response: Any) -> str | None:
    texts = [b.text for b in response.content if getattr(b, "type", None) == "text"]
    return texts[-1] if texts else None


def _outcome_for_stop(stop_reason: str | None) -> Outcome:
    if stop_reason == "end_turn":
        return "ok"
    if stop_reason in ("refusal", "max_tokens", "schema_enforcement_failed"):
        return stop_reason  # type: ignore[return-value]
    return "other_stop"


class LLMClient:
    def __init__(
        self,
        settings: dict[str, Any] | None = None,
        create: Callable[..., Any] | None = None,
    ):
        self.settings = settings if settings is not None else llm_settings()
        self._create = create

    # -- the one place the network is touched ---------------------------------
    def _api_create(self) -> Callable[..., Any]:
        if self._create is None:
            from dotenv import load_dotenv

            load_dotenv(REPO_ROOT / ".env")
            import anthropic

            self._create = anthropic.Anthropic().messages.create
        return self._create

    def request_params(
        self, system: str, messages: list[dict[str, Any]], schema: dict[str, Any]
    ) -> dict[str, Any]:
        s = self.settings
        return {
            "model": s["model"],
            "max_tokens": s["max_tokens"],
            "system": system,
            "messages": messages,
            "output_config": {
                "effort": s["effort"],
                "format": {"type": "json_schema", "schema": to_wire_schema(schema)},
            },
        }

    def call(
        self,
        *,
        system: str,
        messages: list[dict[str, Any]],
        schema: dict[str, Any],
        agent: str | None = None,
        attempt: int = 1,
    ) -> tuple[Any | None, CallRecord]:
        """One API call. Returns (response, record); ``response`` is None on an API error.

        The record has outcome "ok" only if the model stopped normally (``end_turn``);
        whether its text is valid output is decided by the caller.
        """
        params = self.request_params(system, messages, schema)
        sent = copy.deepcopy(params)  # messages grow between attempts: keep what was sent
        started = datetime.now(timezone.utc).isoformat()
        t0 = time.perf_counter()
        try:
            response = self._api_create()(**params)
        except Exception as exc:  # noqa: BLE001 - the SDK has already retried network errors
            if type(exc).__module__.split(".")[0] != "anthropic":
                raise
            record = CallRecord(
                agent=agent, attempt=attempt, request=sent, response=None, stop_reason=None,
                text=None, validation_error=f"{type(exc).__name__}: {exc}", outcome="api_error",
                latency_s=time.perf_counter() - t0, model=params["model"], timestamp=started,
            )
            return None, record
        latency = time.perf_counter() - t0
        stop = getattr(response, "stop_reason", None)
        record = CallRecord(
            agent=agent,
            attempt=attempt,
            request=sent,
            response=response.model_dump(mode="json"),
            stop_reason=stop,
            text=_last_text(response),
            outcome=_outcome_for_stop(stop),
            input_tokens=_usage(response, "input_tokens"),
            output_tokens=_usage(response, "output_tokens"),
            cache_read_input_tokens=_usage(response, "cache_read_input_tokens"),
            cache_creation_input_tokens=_usage(response, "cache_creation_input_tokens"),
            latency_s=latency,
            model=getattr(response, "model", params["model"]),
            timestamp=started,
            request_id=getattr(response, "_request_id", None) or getattr(response, "id", None),
        )
        if record.outcome != "ok":
            record.validation_error = f"the model stopped with stop_reason {stop!r}"
        return response, record

    def generate(
        self,
        *,
        agent: str,
        system: str,
        user: str,
        schema: dict[str, Any],
        validate: Callable[[dict[str, Any]], BaseModel],
    ) -> tuple[BaseModel, list[CallRecord]]:
        """Call the model until its output validates (FR4).

        ``validate`` turns the model's JSON object into a validated model and raises
        ``pydantic.ValidationError`` if it is not valid. On invalid output the Session 2
        error message is sent back as a new user turn, and the model tries again, up
        to ``max_validation_retries`` more times (so at most 1 + retries calls).
        A refusal, ``max_tokens`` or other abnormal stop fails the attempt: that reply
        is discarded and the same messages are sent again. An API error (after the
        SDK's own network retries) ends the run at once. When attempts run out,
        ``StructuredOutputFailed`` is raised with every CallRecord.
        """
        retries = self.settings["max_validation_retries"]
        messages: list[dict[str, Any]] = [{"role": "user", "content": user}]
        records: list[CallRecord] = []
        for attempt in range(1, retries + 2):
            response, record = self.call(
                system=system, messages=messages, schema=schema, agent=agent, attempt=attempt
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
                {"role": "assistant", "content": content_blocks_as_params(response.content)},
                {"role": "user", "content": error},
            ]
        last = records[-1]
        raise StructuredOutputFailed(
            f"{agent}: no valid output after {len(records)} attempts; "
            f"last problem: {last.validation_error}",
            records,
        )
