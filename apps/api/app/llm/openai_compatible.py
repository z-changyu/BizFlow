"""OpenAI-compatible chat completions adapter.

Works with Volcengine Ark's OpenAI-compatible endpoint and any other
``/chat/completions`` compatible service. Vendor SDKs are deliberately not used.
"""

import json
from typing import Any

import httpx

from app.llm.base import (
    LLMConfigError,
    LLMOutputError,
    LLMRequestError,
    LLMUsage,
    ToolCall,
    ToolTurn,
)


def _strip_fences(text: str) -> str:
    stripped = text.strip()
    if not stripped.startswith("```"):
        return stripped
    lines = stripped.splitlines()
    if lines and lines[0].startswith("```"):
        lines = lines[1:]
    if lines and lines[-1].strip() == "```":
        lines = lines[:-1]
    return "\n".join(lines).strip()


def _content_to_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, dict) and isinstance(item.get("text"), str):
                parts.append(item["text"])
        return "".join(parts)
    return ""


class OpenAICompatibleProvider:
    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        model: str,
        timeout: int = 120,
        supports_json_schema: bool = False,
        supports_json_object: bool = True,
        supports_tool_calling: bool = False,
        client: httpx.AsyncClient | None = None,
    ):
        if not base_url.strip():
            raise LLMConfigError("LLM_BASE_URL 未配置")
        if not api_key.strip():
            raise LLMConfigError("LLM_API_KEY 未配置")
        if not model.strip():
            raise LLMConfigError("LLM_MODEL 未配置")
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.timeout = timeout
        self.supports_json_schema = supports_json_schema
        self.supports_json_object = supports_json_object
        self.supports_tool_calling = supports_tool_calling
        self._client = client
        self.usage: list[LLMUsage] = []
        self.call_log: list[dict[str, Any]] = []

    @property
    def _url(self) -> str:
        return f"{self.base_url}/chat/completions"

    @property
    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

    async def _post(self, payload: dict[str, Any]) -> dict[str, Any]:
        if self._client is not None:
            response = await self._client.post(
                self._url, json=payload, headers=self._headers
            )
        else:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(
                    self._url, json=payload, headers=self._headers
                )

        if response.status_code >= 400:
            raise LLMRequestError(
                f"LLM 请求失败：HTTP {response.status_code}",
                status_code=response.status_code,
                raw=response.text[:1000],
            )
        try:
            data = response.json()
        except ValueError as exc:
            raise LLMRequestError(
                f"LLM 响应不是 JSON：{exc}", raw=response.text[:1000]
            ) from exc
        if not isinstance(data, dict):
            raise LLMRequestError("LLM 响应格式不正确")
        return data

    def _extract_content(self, data: dict[str, Any]) -> str:
        choices = data.get("choices")
        if not isinstance(choices, list) or not choices:
            raise LLMOutputError("LLM 响应缺少 choices")
        message = choices[0].get("message") if isinstance(choices[0], dict) else None
        content = message.get("content") if isinstance(message, dict) else None
        text = _content_to_text(content)
        if not text.strip():
            raise LLMOutputError("LLM 响应内容为空")
        return text

    def _record_usage(self, data: dict[str, Any]) -> None:
        raw = data.get("usage")
        if not isinstance(raw, dict):
            return

        def as_int(value: Any) -> int:
            try:
                return int(value)
            except (TypeError, ValueError):
                return 0

        prompt_tokens = as_int(raw.get("prompt_tokens"))
        completion_tokens = as_int(raw.get("completion_tokens"))
        total_tokens = as_int(raw.get("total_tokens")) or (
            prompt_tokens + completion_tokens
        )
        cached_tokens = as_int(raw.get("prompt_cache_hit_tokens"))
        details = raw.get("prompt_tokens_details")
        if isinstance(details, dict):
            cached_tokens = max(cached_tokens, as_int(details.get("cached_tokens")))
        self.usage.append(
            LLMUsage(
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=total_tokens,
                cached_tokens=cached_tokens,
            )
        )

    async def generate_structured(
        self,
        messages: list[dict[str, str]],
        json_schema: dict[str, Any],
        model: str | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": model or self.model,
            "messages": messages,
            "temperature": 0,
        }

        if self.supports_json_schema:
            payload["response_format"] = {
                "type": "json_schema",
                "json_schema": {
                    "name": "extraction_result",
                    "schema": json_schema,
                    "strict": True,
                },
            }
        elif self.supports_json_object:
            payload["response_format"] = {"type": "json_object"}

        try:
            data = await self._post(payload)
        except LLMRequestError as exc:
            if (
                "response_format" in payload
                and exc.status_code in (400, 404, 422)
            ):
                payload.pop("response_format", None)
                data = await self._post(payload)
            else:
                raise

        self._record_usage(data)
        text = self._extract_content(data)
        try:
            parsed = json.loads(_strip_fences(text))
        except json.JSONDecodeError as exc:
            raise LLMOutputError(
                f"模型输出不是合法 JSON：{exc}", raw=text[:2000]
            ) from exc
        if not isinstance(parsed, dict):
            raise LLMOutputError("模型输出不是 JSON 对象", raw=text[:2000])
        self.call_log.append(
            {
                "messages": messages,
                "json_schema": json_schema,
                "model": payload["model"],
                "raw_output": parsed,
                "usage": (
                    self.usage[-1].to_dict() if self.usage else None
                ),
            }
        )
        return parsed

    async def generate_text(
        self, messages: list[dict[str, str]], model: str | None = None
    ) -> str:
        data = await self._post(
            {
                "model": model or self.model,
                "messages": messages,
                "temperature": 0,
            }
        )
        self._record_usage(data)
        return self._extract_content(data)

    async def generate_with_tools(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        model: str | None = None,
    ) -> ToolTurn:
        if not self.supports_tool_calling:
            raise LLMConfigError("当前 Provider 未启用 Tool Calling")
        if not tools:
            raise LLMConfigError("Tool Calling 至少需要一个工具定义")

        payload: dict[str, Any] = {
            "model": model or self.model,
            "messages": messages,
            "temperature": 0,
            "tools": tools,
            "tool_choice": "auto",
        }
        data = await self._post(payload)
        self._record_usage(data)

        choices = data.get("choices")
        if not isinstance(choices, list) or not choices:
            raise LLMOutputError("LLM 响应缺少 choices")
        raw_message = choices[0].get("message") if isinstance(choices[0], dict) else None
        if not isinstance(raw_message, dict):
            raise LLMOutputError("LLM 响应缺少 message")

        calls: list[ToolCall] = []
        raw_calls = raw_message.get("tool_calls")
        if isinstance(raw_calls, list):
            for index, item in enumerate(raw_calls):
                if not isinstance(item, dict):
                    continue
                function = item.get("function")
                if not isinstance(function, dict):
                    continue
                name = function.get("name")
                if not isinstance(name, str) or not name:
                    continue
                raw_arguments = function.get("arguments")
                if isinstance(raw_arguments, str):
                    try:
                        arguments = json.loads(raw_arguments or "{}")
                    except json.JSONDecodeError:
                        arguments = {}
                elif isinstance(raw_arguments, dict):
                    arguments = raw_arguments
                else:
                    arguments = {}
                if not isinstance(arguments, dict):
                    arguments = {}
                calls.append(
                    ToolCall(
                        id=str(item.get("id") or f"call_{index}"),
                        name=name,
                        arguments=arguments,
                    )
                )

        content = _content_to_text(raw_message.get("content")) or None
        message: dict[str, Any] = {"role": "assistant", "content": content}
        if isinstance(raw_calls, list) and raw_calls:
            message["tool_calls"] = raw_calls

        self.call_log.append(
            {
                "messages": messages,
                "tools": [item.get("function", {}).get("name") for item in tools],
                "model": payload["model"],
                "tool_calls": [call.to_dict() for call in calls],
                "content": content,
                "usage": self.usage[-1].to_dict() if self.usage else None,
            }
        )
        return ToolTurn(tool_calls=calls, content=content, message=message)
