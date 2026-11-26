"""
Cost guard (tiêu chí 8).

- Cộng dồn chi phí LLM (tính theo token) vào Redis.
- Tổng chi phí đạt/vượt DAILY_BUDGET_USD (hoặc MONTHLY_BUDGET_USD) -> HTTP 402.
"""
from datetime import datetime, timezone

from fastapi import HTTPException

from app.config import settings
from app.redis_client import r

# Giá USD / 1K tokens (tham khảo gpt-4o-mini)
PRICE_INPUT_PER_1K = 0.00015
PRICE_OUTPUT_PER_1K = 0.0006


def _daily_cost_key() -> str:
    return f"cost:daily:{datetime.now(timezone.utc).strftime('%Y-%m-%d')}"


def _effective_budget_usd() -> float:
    return min(settings.daily_budget_usd, settings.monthly_budget_usd)


def check_budget() -> None:
    """Gọi TRƯỚC khi gọi LLM. Hết budget -> raise HTTPException(status_code=402)."""
    if r is None:
        return
    try:
        spent = float(r.get(_daily_cost_key()) or 0.0)
    except Exception:
        return

    budget = _effective_budget_usd()
    if spent >= budget:
        raise HTTPException(
            status_code=402,
            detail={
                "error": "LLM budget exceeded",
                "spent_usd": round(spent, 6),
                "budget_usd": budget,
            },
        )


def record_cost(input_tokens: int, output_tokens: int) -> float:
    """Gọi SAU khi gọi LLM. Cộng chi phí của request vào tổng trong Redis, trả về chi phí request."""
    cost = (input_tokens / 1000.0) * PRICE_INPUT_PER_1K + (
        output_tokens / 1000.0
    ) * PRICE_OUTPUT_PER_1K

    if r is not None:
        try:
            key = _daily_cost_key()
            r.incrbyfloat(key, cost)
            r.expire(key, 2 * 24 * 3600)
        except Exception:
            pass

    return cost
