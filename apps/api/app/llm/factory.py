"""Provider factory driven by settings."""

from app.core.config import settings
from app.llm.base import LLMProvider
from app.llm.fake import FakeProvider
from app.llm.openai_compatible import OpenAICompatibleProvider
from app.llm.replay import ReplayProvider


def build_provider() -> LLMProvider:
    if settings.is_fixture_mode:
        from app.services.fixtures import load_fixture

        fixture = load_fixture(settings.fixture_default_id)
        calls = fixture.get("llm_calls") or [
            {
                "messages": [],
                "json_schema": {},
                "model": "fixture",
                "raw_output": fixture.get("output") or {},
                "usage": None,
            }
        ]
        return ReplayProvider(calls)
    if settings.llm_provider == "fake":
        return FakeProvider([])
    return OpenAICompatibleProvider(
        base_url=settings.llm_base_url,
        api_key=settings.llm_api_key,
        model=settings.llm_model,
        timeout=settings.llm_timeout_seconds,
        supports_json_schema=settings.llm_supports_json_schema,
        supports_json_object=settings.llm_supports_json_object,
        supports_tool_calling=settings.llm_supports_tool_calling,
    )
