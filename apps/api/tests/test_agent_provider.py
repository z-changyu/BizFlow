import json

import httpx
import pytest

from app.llm.base import LLMConfigError, LLMOutputError
from app.llm.openai_compatible import OpenAICompatibleProvider


def _provider(client: httpx.AsyncClient, **kwargs) -> OpenAICompatibleProvider:
    return OpenAICompatibleProvider(
        base_url="https://example.com/v1",
        api_key="test-key",
        model="test-model",
        client=client,
        **kwargs,
    )


async def test_structured_output_parses_json() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "choices": [
                    {"message": {"content": json.dumps({"stage_code": "needs_confirmed"})}}
                ]
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = _provider(client)
        result = await provider.generate_structured(
            [{"role": "user", "content": "hello"}], {"type": "object"}
        )

    assert result == {"stage_code": "needs_confirmed"}


async def test_json_schema_falls_back_on_unsupported_error() -> None:
    calls: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        calls.append(body)
        response_format = body.get("response_format") or {}
        if response_format.get("type") == "json_schema":
            return httpx.Response(400, json={"error": {"message": "unsupported"}})
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": '{"ok": true}'}}]},
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = _provider(
            client, supports_json_schema=True, supports_json_object=True
        )
        result = await provider.generate_structured(
            [{"role": "user", "content": "hello"}], {"type": "object"}
        )

    assert result == {"ok": True}
    assert len(calls) == 2
    assert "response_format" not in calls[1]


async def test_usage_is_recorded_from_response() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": '{"ok": true}'}}],
                "usage": {
                    "prompt_tokens": 120,
                    "completion_tokens": 30,
                    "total_tokens": 150,
                    "prompt_tokens_details": {"cached_tokens": 20},
                },
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = _provider(client)
        await provider.generate_structured(
            [{"role": "user", "content": "hello"}], {"type": "object"}
        )

    assert len(provider.usage) == 1
    assert provider.usage[0].to_dict() == {
        "prompt_tokens": 120,
        "completion_tokens": 30,
        "total_tokens": 150,
        "cached_tokens": 20,
        "calls": 1,
    }


async def test_json_object_falls_back_on_unsupported_error() -> None:
    calls: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        calls.append(body)
        if "response_format" in body:
            return httpx.Response(400, json={"error": {"message": "unsupported"}})
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": '{"ok": true}'}}]},
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = _provider(
            client, supports_json_schema=False, supports_json_object=True
        )
        result = await provider.generate_structured(
            [{"role": "user", "content": "hello"}], {"type": "object"}
        )

    assert result == {"ok": True}
    assert len(calls) == 2
    assert "response_format" not in calls[1]


async def test_invalid_json_raises_output_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200, json={"choices": [{"message": {"content": "not json"}}]}
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = _provider(client)
        with pytest.raises(LLMOutputError):
            await provider.generate_structured(
                [{"role": "user", "content": "hello"}], {"type": "object"}
            )


async def test_http_error_raises_request_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, text="rate limited")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = _provider(client)
        with pytest.raises(Exception) as exc_info:
            await provider.generate_structured(
                [{"role": "user", "content": "hello"}], {"type": "object"}
            )

    assert getattr(exc_info.value, "status_code", None) == 429


def test_missing_api_key_raises_config_error() -> None:
    with pytest.raises(LLMConfigError):
        OpenAICompatibleProvider(
            base_url="https://example.com/v1", api_key="", model="test-model"
        )
