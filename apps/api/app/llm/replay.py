"""Replay provider backed by recorded LLM calls; never calls a network."""

from typing import Any

from app.llm.base import LLMOutputError, LLMUsage


class ReplayProvider:
    def __init__(self, calls: list[dict[str, Any]]):
        self._calls = list(calls)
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
