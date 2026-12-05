"""Deterministic provider used by tests and local no-key development."""

from typing import Any

from app.llm.base import LLMOutputError, LLMUsage


class FakeProvider:
    def __init__(
        self,
        responses: list[dict[str, Any] | Exception] | None = None,
        *,
        text: str = "{}",
        usages: list[LLMUsage] | None = None,
    ):
        self._responses = list(responses or [])
        self._text = text
        self._usages = list(usages or [])
        self.calls: list[dict[str, Any]] = []
        self.usage: list[LLMUsage] = []
        self.call_log: list[dict[str, Any]] = []

    def _record_usage(self) -> None:
        if self._usages:
            self.usage.append(self._usages.pop(0))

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
        self._record_usage()
        self.call_log.append(
            {
                "messages": messages,
                "json_schema": json_schema,
                "model": model,
                "raw_output": item,
                "usage": (
                    self.usage[-1].to_dict() if self.usage else None
                ),
            }
        )
        return item

    async def generate_text(
        self, messages: list[dict[str, str]], model: str | None = None
    ) -> str:
        self.calls.append({"messages": messages, "model": model})
        self._record_usage()
        return self._text
