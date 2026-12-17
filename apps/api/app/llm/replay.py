"""Replay provider backed by recorded LLM calls; never calls a network."""

from typing import Any

from app.llm.base import LLMOutputError, LLMUsage, ToolCall, ToolTurn


class ReplayProvider:
    def __init__(self, calls: list[dict[str, Any]]):
        self._calls = [
            call for call in calls if not isinstance(call.get("tool_calls"), list)
        ]
        self._tool_calls = [
            call for call in calls if isinstance(call.get("tool_calls"), list)
        ]
        self.supports_tool_calling = bool(self._tool_calls)
        self.usage: list[LLMUsage] = []
        self.call_log: list[dict[str, Any]] = []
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
        if not self._calls:
            raise LLMOutputError("Replay fixture 没有剩余 LLM 调用")
        call = self._calls.pop(0)
        raw = call.get("raw_output")
        if not isinstance(raw, dict):
            raise LLMOutputError("Replay fixture 缺少 raw_output")
        self.call_log.append(
            {
                "messages": messages,
                "json_schema": json_schema,
                "model": model,
                "raw_output": raw,
                "usage": call.get("usage"),
            }
        )
        return raw

    async def generate_text(
        self, messages: list[dict[str, str]], model: str | None = None
    ) -> str:
        return ""

    async def generate_with_tools(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        model: str | None = None,
    ) -> ToolTurn:
        if not self.supports_tool_calling:
            raise LLMOutputError("Replay fixture 没有录制工具调用")
        if not self._tool_calls:
            raise LLMOutputError("Replay fixture 没有剩余工具调用")
        call = self._tool_calls.pop(0)
        recorded = call.get("tool_calls") or []
        calls: list[ToolCall] = []
        for index, item in enumerate(recorded):
            if not isinstance(item, dict):
                continue
            name = item.get("name")
            if not isinstance(name, str) or not name:
                continue
            arguments = item.get("arguments")
            calls.append(
                ToolCall(
                    id=str(item.get("id") or f"call_{index}"),
                    name=name,
                    arguments=arguments if isinstance(arguments, dict) else {},
                )
            )
        content = call.get("content")
        self.call_log.append(
            {
                "messages": messages,
                "tools": [spec.get("function", {}).get("name") for spec in tools],
                "model": model,
                "tool_calls": [item.to_dict() for item in calls],
                "content": content if isinstance(content, str) else None,
                "usage": call.get("usage"),
            }
        )
        return ToolTurn(
            tool_calls=calls,
            content=content if isinstance(content, str) else None,
        )
