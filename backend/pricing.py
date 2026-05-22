"""Token pricing calculator and cost estimation."""

from dataclasses import dataclass


@dataclass
class ModelPricing:
    """Pricing per million tokens."""
    name: str
    input_price: float  # $/1M tokens
    output_price: float  # $/1M tokens
    reasoning_price: float  # $/1M tokens (same as output if not separate)


# MiMo API pricing (as of 2026)
# Based on Xiaomi MiMo Orbit 100T Token Creator Program and platform pricing
MODELS = {
    "mimo-v2.5-pro": ModelPricing(
        name="MiMo v2.5 Pro",
        input_price=0.60,
        output_price=2.40,
        reasoning_price=2.40,
    ),
    "mimo-v2.5-flash": ModelPricing(
        name="MiMo v2.5 Flash",
        input_price=0.15,
        output_price=0.60,
        reasoning_price=0.60,
    ),
    "mimo-v2.5-reasoning": ModelPricing(
        name="MiMo v2.5 Reasoning",
        input_price=0.80,
        output_price=3.20,
        reasoning_price=3.20,
    ),
    "mimo-v2.0-pro": ModelPricing(
        name="MiMo v2.0 Pro",
        input_price=0.40,
        output_price=1.60,
        reasoning_price=1.60,
    ),
    # Fallback for unknown models
    "default": ModelPricing(
        name="Unknown Model",
        input_price=1.00,
        output_price=3.00,
        reasoning_price=3.00,
    ),
}


def calculate_cost(
    model: str,
    prompt_tokens: int,
    completion_tokens: int,
    reasoning_tokens: int = 0,
) -> float:
    """Calculate cost in USD for a request."""
    pricing = MODELS.get(model, MODELS["default"])

    input_cost = (prompt_tokens / 1_000_000) * pricing.input_price
    output_cost = ((completion_tokens - reasoning_tokens) / 1_000_000) * pricing.output_price
    reasoning_cost = (reasoning_tokens / 1_000_000) * pricing.reasoning_price

    return round(input_cost + output_cost + reasoning_cost, 6)


def estimate_monthly_cost(
    daily_requests: int,
    avg_prompt_tokens: int,
    avg_completion_tokens: int,
    avg_reasoning_tokens: int,
    model: str = "mimo-v2.5-pro",
) -> dict:
    """Estimate monthly cost based on daily averages."""
    monthly_requests = daily_requests * 30
    total_prompt = monthly_requests * avg_prompt_tokens
    total_completion = monthly_requests * avg_completion_tokens
    total_reasoning = monthly_requests * avg_reasoning_tokens

    cost = calculate_cost(model, total_prompt, total_completion, total_reasoning)

    return {
        "monthly_requests": monthly_requests,
        "total_prompt_tokens": total_prompt,
        "total_completion_tokens": total_completion,
        "total_reasoning_tokens": total_reasoning,
        "total_tokens": total_prompt + total_completion,
        "estimated_cost_usd": round(cost, 2),
        "daily_cost_usd": round(cost / 30, 2),
        "model": model,
        "pricing": {
            "input_per_1m": MODELS.get(model, MODELS["default"]).input_price,
            "output_per_1m": MODELS.get(model, MODELS["default"]).output_price,
            "reasoning_per_1m": MODELS.get(model, MODELS["default"]).reasoning_price,
        },
    }


def get_all_pricing() -> dict:
    """Get pricing for all models."""
    return {
        key: {
            "name": p.name,
            "input_per_1m": p.input_price,
            "output_per_1m": p.output_price,
            "reasoning_per_1m": p.reasoning_price,
        }
        for key, p in MODELS.items()
    }
