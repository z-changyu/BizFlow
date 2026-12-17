"""Token aggregation and configurable LLM cost estimation."""

from decimal import ROUND_HALF_UP, Decimal

from app.core.config import settings
from app.llm.base import LLMUsage

MILLION = Decimal("1000000")
COST_QUANT = Decimal("0.0001")


def aggregate_usage(items: list[LLMUsage]) -> dict[str, int] | None:
    if not items:
        return None
    total = LLMUsage(calls=0)
    for item in items:
        total.add(item)
    return total.to_dict()


def estimate_cost(usage: dict[str, int]) -> tuple[Decimal | None, str]:
    """Return (cost, currency); cost is None until both prices are configured.

    Cached prompt tokens are billed at ``llm_cached_input_price_per_million``
    when configured, otherwise at the normal input price.
    """
    currency = (settings.llm_cost_currency or "CNY").upper()[:3]
    input_price = settings.llm_input_price_per_million
    output_price = settings.llm_output_price_per_million
    if input_price is None or output_price is None:
        return None, currency
    cached_price = settings.llm_cached_input_price_per_million
    if cached_price is None:
        cached_price = input_price
    prompt = Decimal(int(usage.get("prompt_tokens", 0)))
    cached = Decimal(int(usage.get("cached_tokens", 0)))
    uncached = max(Decimal(0), prompt - cached)
    completion = Decimal(int(usage.get("completion_tokens", 0)))
    cost = (
        uncached / MILLION * input_price
        + cached / MILLION * cached_price
        + completion / MILLION * output_price
    )
    return cost.quantize(COST_QUANT, rounding=ROUND_HALF_UP), currency
