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
