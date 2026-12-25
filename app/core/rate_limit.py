"""In-memory sliding-window rate limiter for brute-force and abuse protection."""

from collections import defaultdict, deque
from threading import Lock
import time
from typing import Callable

from fastapi import HTTPException, Request, status

from app.core.config import settings

_buckets: dict[str, deque[float]] = defaultdict(deque)
_lock = Lock()
_MAX_TRACKED_BUCKETS = 10_000


def reset_rate_limiter() -> None:
    """Clear all rate-limit buckets (used in automated tests)."""
    with _lock:
        _buckets.clear()


def _extract_client_key(request: Request) -> str:
    """Extract client IP address safely without trusting spoofable proxy headers."""
    client_host = request.client.host if request.client and request.client.host else "unknown"
    if client_host in settings.TRUSTED_PROXIES:
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            first_ip = forwarded.split(",")[0].strip()
            if first_ip:
                return first_ip
    return client_host


def _prune_stale_buckets(now: float, max_age: float) -> None:
    """Remove empty or expired buckets to bound memory usage."""
    stale_keys = [
        k for k, q in _buckets.items()
        if not q or (now - q[-1]) > max_age
    ]
    for k in stale_keys:
        _buckets.pop(k, None)


def rate_limit(
    bucket_name: str,
    max_requests: int,
    window_seconds: int = 60,
) -> Callable[[Request], None]:
    """Return a FastAPI dependency enforcing IP-scoped sliding-window rate limits."""

    def _dependency(request: Request) -> None:
        client_ip = _extract_client_key(request)
        key = f"{bucket_name}:{client_ip}"
        now = time.monotonic()
        cutoff = now - window_seconds

        with _lock:
            if len(_buckets) > _MAX_TRACKED_BUCKETS:
                _prune_stale_buckets(now, window_seconds)

            q = _buckets[key]
            while q and q[0] <= cutoff:
                q.popleft()

            if len(q) >= max_requests:
                retry_after = max(1, int(window_seconds - (now - q[0])))
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Çok fazla istek gönderdiniz. Lütfen kısa bir süre bekleyip tekrar deneyin.",
                    headers={"Retry-After": str(retry_after)},
                )

            q.append(now)

    return _dependency
