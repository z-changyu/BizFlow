"""Deterministic provider used by tests and local no-key development."""

from typing import Any

from app.llm.base import LLMOutputError, LLMUsage, ToolCall, ToolTurn


class FakeProvider:
    def __init__(
        self,
        responses: list[dict[str, Any] | Exception] | None = None,
        *,
        text: str = "{}",
        usages: list[LLMUsage] | None = None,
        tool_turns: list[ToolTurn | Exception] | None = None,
        supports_tool_calling: bool = False,
    ):
        self._responses = list(responses or [])
        self._text = text
        self._usages = list(usages or [])
        self._tool_turns = list(tool_turns or [])
        self.supports_tool_calling = supports_tool_calling or bool(tool_turns)
        self.calls: list[dict[str, Any]] = []
        self.tool_calls: list[dict[str, Any]] = []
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

    async def generate_with_tools(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        model: str | None = None,
    ) -> ToolTurn:
        if not self.supports_tool_calling:
            raise LLMOutputError("FakeProvider 未启用 Tool Calling")
        self.tool_calls.append(
            {"messages": messages, "tools": tools, "model": model}
        )
        if not self._tool_turns:
            raise LLMOutputError("FakeProvider 没有剩余工具轮次")
        item = self._tool_turns.pop(0)
        if isinstance(item, Exception):
            raise item
        self._record_usage()
        self.call_log.append(
            {
                "messages": messages,
                "tools": [spec.get("function", {}).get("name") for spec in tools],
                "model": model,
                "tool_calls": [call.to_dict() for call in item.tool_calls],
                "content": item.content,
                "usage": self.usage[-1].to_dict() if self.usage else None,
            }
        )
        return item


def tool_turn(
    calls: list[tuple[str, dict[str, Any]]], content: str | None = None
) -> ToolTurn:
    """Build a scripted ToolTurn for tests."""
    return ToolTurn(
        tool_calls=[
            ToolCall(id=f"call_{index}", name=name, arguments=arguments)
            for index, (name, arguments) in enumerate(calls)
        ],
        content=content,
    )
