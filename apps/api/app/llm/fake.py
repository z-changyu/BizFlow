"""Deterministic provider used by tests and local no-key development."""

from typing import Any

from app.llm.base import LLMOutputError


class FakeProvider:
    def __init__(
        self,
        responses: list[dict[str, Any] | Exception] | None = None,
        *,
        text: str = "{}",
    ):
        self._responses = list(responses or [])
        self._text = text
        self.calls: list[dict[str, Any]] = []

    async def generate_structured(
        self,
        messages: list[dict[str, str]],
        json_schema: dict[str, Any],
        model: str | None = None,
    ) -> dict[str, Any]:
        self.calls.append(
            {"messages": messages, "json_schema": json_schema, "model": model}
        )
        if not self._responses:
            raise LLMOutputError("FakeProvider 没有剩余响应")
        item = self._responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    async def generate_text(
        self, messages: list[dict[str, str]], model: str | None = None
    ) -> str:
        self.calls.append({"messages": messages, "model": model})
        return self._text
