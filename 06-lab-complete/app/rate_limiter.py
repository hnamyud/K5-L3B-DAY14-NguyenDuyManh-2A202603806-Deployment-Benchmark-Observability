"""
Rate limiting (tiêu chí 7) — Sliding window 60 giây lưu trong Redis Sorted Set.

- Mỗi API key tối đa RATE_LIMIT_PER_MINUTE request / 60 giây.
- Vượt giới hạn -> HTTP 429 kèm header Retry-After.
- State lưu trong Redis để dùng chung giữa nhiều worker/instance và bền qua restart.
"""
import time
import uuid

from fastapi import HTTPException

from app.config import settings
from app.redis_client import r

WINDOW_SECONDS = 60


def check_rate_limit(key: str) -> None:
    """Kiểm tra rate limit theo sliding window 60 giây trên Redis."""
    if r is None:
        raise HTTPException(status_code=503, detail="Rate limiter storage unavailable")

    now = time.time()
    window_start = now - WINDOW_SECONDS
    redis_key = f"ratelimit:{key}"
    member = f"{now}:{uuid.uuid4().hex[:8]}"

    try:
        pipe = r.pipeline()
        pipe.zremrangebyscore(redis_key, 0, window_start)
        pipe.zcard(redis_key)
        _, current_count = pipe.execute()

        if current_count >= settings.rate_limit_per_minute:
            raise HTTPException(
                status_code=429,
                detail="Rate limit exceeded. Please try again later.",
                headers={"Retry-After": str(WINDOW_SECONDS)},
            )

        pipe = r.pipeline()
        pipe.zadd(redis_key, {member: now})
        pipe.expire(redis_key, WINDOW_SECONDS + 5)
        pipe.execute()
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Rate limiter storage unavailable") from exc
