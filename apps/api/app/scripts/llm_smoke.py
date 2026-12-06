"""Minimal live LLM smoke test; consumes a small number of tokens."""

import asyncio

from app.core.config import settings
from app.llm.openai_compatible import OpenAICompatibleProvider


async def main() -> int:
    provider = OpenAICompatibleProvider(
        base_url=settings.llm_base_url,
        api_key=settings.llm_api_key,
        model=settings.llm_model,
        timeout=min(settings.llm_timeout_seconds, 60),
        supports_json_schema=settings.llm_supports_json_schema,
        supports_json_object=settings.llm_supports_json_object,
    )
    result = await provider.generate_structured(
        [
            {
                "role": "system",
                "content": "只返回 JSON 对象，不要解释。",
            },
            {
                "role": "user",
                "content": '返回 {"ok": true}',
            },
        ],
        {
            "type": "object",
            "properties": {"ok": {"type": "boolean"}},
            "required": ["ok"],
            "additionalProperties": False,
        },
    )
    print("llm_result", result)
    if provider.usage:
        print("llm_usage", provider.usage[-1].to_dict())
    return 0 if result.get("ok") is True else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
