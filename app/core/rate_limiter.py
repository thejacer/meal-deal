"""Rate limiting utilities for preventing brute force attacks on authentication endpoints."""

import time
from collections import defaultdict
from dataclasses import dataclass
from typing import Callable, Dict, Optional


@dataclass
class RateLimitExceeded:
    """Result dataclass indicating rate limit status."""

    exceeded: bool = True
    retry_after: Optional[int] = None

    current_count: int = 0
    max_requests: int = 0


class InMemoryRateLimiter:
    """In-memory rate limiter with configurable limits for authentication endpoints.
    
    Uses sliding window algorithm to track request counts per identifier (IP/email).
    Thread-safe implementation suitable for production use without external storage dependencies.
    """

    def __init__(
        self,
        window_seconds: int = 60,
        max_requests: int = 5,
        key_prefix: str = "rate_limit:",
    ) -> None:
        """Initialize rate limiter with custom constraints."""
        self.window_seconds = window_seconds
        self.max_requests = max_requests
        self.key_prefix = key_prefix
        self.limits: Dict[str, list] = defaultdict(list)
        self._lock = __import__("threading").Lock()

    def is_rate_limited(self, identifier: str) -> RateLimitExceeded:
        """Check if an identifier has exceeded rate limits."""
        current_time = time.time()

        # Clean old entries outside the window
        with self._lock:
            timestamps = list(self.limits[identifier])

            cutoff_time = current_time - self.window_seconds
            recent_timestamps = [ts for ts in timestamps if ts > cutoff_time]

            if len(recent_timestamps) < len(timestamps):
                self.limits[identifier] = recent_timestamps

            exceeded = len(recent_timestamps) >= self.max_requests

            retry_after = None
            if exceeded and len(recent_timestamps) > 0:
                oldest_recent = min(recent_timestamps)
                retry_after = max(1, int(self.window_seconds - (current_time - oldest_recent)))

            return RateLimitExceeded(
                exceeded=exceeded,
                retry_after=retry_after,
                current_count=len(recent_timestamps),
                max_requests=self.max_requests
            )

    def record_request(self, identifier: str) -> bool:
        """Record a request for an identifier.
        
        Returns True if recording succeeded, False if rate limited.
        """
        current_time = time.time()

        with self._lock:
            timestamps = list(self.limits[identifier])

            cutoff_time = current_time - self.window_seconds
            recent = [ts for ts in timestamps if ts > cutoff_time]

            if len(recent) >= self.max_requests:
                return False

            self.limits[identifier].append(current_time)

            return True


_global_limiter: Optional[InMemoryRateLimiter] = None


def get_rate_limiter() -> InMemoryRateLimiter:
    """Get global singleton instance of rate limiter."""
    global _global_limiter

    if _global_limiter is None:
        _global_limiter = InMemoryRateLimiter(window_seconds=60, max_requests=5)

    return _global_limiter


auth_limiter = get_rate_limiter()


@dataclass
class AuthRateLimitResult:
    """Result of authentication endpoint rate limiting check."""

    allowed: bool
    remaining_requests: int
    reset_after_seconds: int
    message: str = ""


def create_rate_limit_dependency(
    window_seconds: int = 60,
    max_requests: int = 5,
    error_message: str = "Too many attempts. Please try again later.",
) -> Callable:
    """Factory function to create FastAPI rate-limit dependency."""
    limiter = InMemoryRateLimiter(window_seconds=window_seconds, max_requests=max_requests)

    def rate_limit_dependency(identifier: str) -> AuthRateLimitResult:
        """Dependency check for authentication endpoints."""
        limit_check = limiter.is_rate_limited(identifier)

        if limit_check.exceeded:
            raise __import__("fastapi").HTTPException(
                status_code=429,
                detail=error_message
            )

        limiter.record_request(identifier)

        return AuthRateLimitResult(
            allowed=True,
            remaining_requests=max_requests - limit_check.current_count - 1,
            reset_after_seconds=window_seconds,
            message="Rate limit check passed"
        )

    return rate_limit_dependency


def get_identifier_from_request(request) -> str:
    """Extract unique identifier from FastAPI request for rate limiting."""
    forwarded_for = request.headers.get("X-Forwarded-For", "")

    if forwarded_for:
        ip_list = [x.strip() for x in forwarded_for.split(",")]
        return ip_list[0] if ip_list else "unknown"

    fallback_host = str(request.client.host) if request.client else "unknown"
    return fallback_host


__all__: list[str] = [
    "InMemoryRateLimiter",
    "get_rate_limiter",
    "@auth_limiter",
    "AuthRateLimitResult",
    "create_rate_limit_dependency",
    "get_identifier_from_request"
]
