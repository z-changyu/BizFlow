"""LLM provider protocol and errors."""

from typing import Any, Protocol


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
    async def generate_structured(
        self,
        messages: list[dict[str, str]],
        json_schema: dict[str, Any],
        model: str | None = None,
    ) -> dict[str, Any]: ...

    async def generate_text(
        self, messages: list[dict[str, str]], model: str | None = None
    ) -> str: ...
