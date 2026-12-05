"""Provider factory driven by settings."""

from app.core.config import settings
from app.llm.base import LLMProvider
from app.llm.fake import FakeProvider
from app.llm.openai_compatible import OpenAICompatibleProvider


def build_provider() -> LLMProvider:
    if settings.llm_provider == "fake":
        return FakeProvider([])
    return OpenAICompatibleProvider(
        base_url=settings.llm_base_url,
        api_key=settings.llm_api_key,
        model=settings.llm_model,
        timeout=settings.llm_timeout_seconds,
        supports_json_schema=settings.llm_supports_json_schema,
        supports_json_object=settings.llm_supports_json_object,
    )
