"""LLM provider protocol and errors."""

from dataclasses import dataclass
from typing import Any, Protocol


@dataclass
class LLMUsage:
    """Token usage reported by one chat-completions call."""

    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    cached_tokens: int = 0
    calls: int = 1

    def add(self, other: "LLMUsage") -> None:
        self.prompt_tokens += other.prompt_tokens
        self.completion_tokens += other.completion_tokens
        self.total_tokens += other.total_tokens
        self.cached_tokens += other.cached_tokens
        self.calls += other.calls

    def to_dict(self) -> dict[str, int]:
        return {
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "total_tokens": self.total_tokens,
            "cached_tokens": self.cached_tokens,
            "calls": self.calls,
        }


@dataclass
class ToolCall:
    """One tool invocation requested by the model."""

    id: str
    name: str
    arguments: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {"id": self.id, "name": self.name, "arguments": self.arguments}


@dataclass
class ToolTurn:
    """Result of one tool-calling round: either tool calls or final content."""

    tool_calls: list[ToolCall]
    content: str | None = None
    message: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "tool_calls": [call.to_dict() for call in self.tool_calls],
            "content": self.content,
        }


class LLMError(Exception):
    code = "llm_error"

    def __init__(self, message: str, *, raw: str | None = None):
        super().__init__(message)
        self.raw = raw


class LLMConfigError(LLMError):
    code = "llm_config_error"


class LLMRequestError(LLMError):
    code = "llm_request_error"

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        raw: str | None = None,
    ):
        super().__init__(message, raw=raw)
        self.status_code = status_code


class LLMOutputError(LLMError):
    code = "llm_output_error"


class LLMProvider(Protocol):
    usage: list[LLMUsage]
    call_log: list[dict[str, Any]]
    supports_tool_calling: bool

    async def generate_structured(
        self,
        messages: list[dict[str, str]],
        json_schema: dict[str, Any],
        model: str | None = None,
    ) -> dict[str, Any]: ...

    async def generate_text(
        self, messages: list[dict[str, str]], model: str | None = None
    ) -> str: ...

    async def generate_with_tools(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        model: str | None = None,
    ) -> ToolTurn: ...
