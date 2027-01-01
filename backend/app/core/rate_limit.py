import hashlib
import threading
import time
import uuid
from collections import defaultdict, deque
from typing import Deque

from fastapi import HTTPException, Request
import redis

from app.core.config import settings

_lock = threading.Lock()
_events: dict[str, Deque[float]] = defaultdict(deque)
_login_failures: dict[str, tuple[int, float]] = {}
_login_locks: dict[str, float] = {}
_redis = None

_RATE_SCRIPT = """
local key = KEYS[1]
local now = tonumber(ARGV[1])
local cutoff = tonumber(ARGV[2])
local limit = tonumber(ARGV[3])
local member = ARGV[4]
redis.call('ZREMRANGEBYSCORE', key, '-inf', cutoff)
local count = redis.call('ZCARD', key)
if count >= limit then
  local first = redis.call('ZRANGE', key, 0, 0, 'WITHSCORES')
  return {0, math.max(1, tonumber(first[2]) + (now - cutoff) - now)}
end
redis.call('ZADD', key, now, member)
redis.call('EXPIRE', key, math.ceil(now - cutoff) + 1)
return {1, 0}
"""


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _redis_client():
    global _redis
    if not settings.RATE_LIMIT_REDIS_URL:
        return None
    if _redis is None:
        try:
            _redis = redis.Redis.from_url(settings.RATE_LIMIT_REDIS_URL, decode_responses=True)
            _redis.ping()
        except (redis.exceptions.RedisError, ValueError) as error:
            raise HTTPException(
                status_code=503,
                detail="Rate-limit storage is unavailable.",
            ) from error
    return _redis


def rate_limit_storage_status() -> str:
    if not settings.RATE_LIMIT_REDIS_URL:
        return "unavailable" if settings.ENVIRONMENT == "production" else "in_memory"
    try:
        client = _redis_client()
        if client is None:
            return "unavailable"
        client.ping()
    except (HTTPException, redis.exceptions.RedisError, ValueError):
        return "unavailable"
    return "ok"


def check_rate_limit(key: str, limit: int, window_seconds: int) -> None:
    now = time.time()
    redis_client = _redis_client()
    if redis_client is not None:
        try:
            allowed, retry_after = redis_client.eval(
                _RATE_SCRIPT,
                1,
                f"playgov:rate:{key}",
                now,
                now - window_seconds,
                limit,
                uuid.uuid4().hex,
            )
        except redis.exceptions.RedisError as error:
            raise HTTPException(status_code=503, detail="Rate-limit storage is unavailable.") from error
        if not int(allowed):
            raise HTTPException(
                status_code=429,
                detail="Too many requests. Please try again later.",
                headers={"Retry-After": str(max(1, int(retry_after)))},
            )
        return

    with _lock:
        events = _events[key]
        cutoff = now - window_seconds
        while events and events[0] <= cutoff:
            events.popleft()
        if len(events) >= limit:
            retry_after = max(1, int(events[0] + window_seconds - now))
            raise HTTPException(
                status_code=429,
                detail="Too many requests. Please try again later.",
                headers={"Retry-After": str(retry_after)},
            )
        events.append(now)
        if len(_events) > 20000:
            stale_keys = [event_key for event_key, times in _events.items() if not times or times[-1] <= cutoff]
            for event_key in stale_keys:
                _events.pop(event_key, None)


def check_ip_rate_limit(request: Request, scope: str, limit: int, window_seconds: int) -> None:
    check_rate_limit(f"{scope}:ip:{_client_ip(request)}", limit, window_seconds)


def check_user_rate_limit(
    request: Request | None,
    scope: str,
    user_id: object,
    limit: int,
    window_seconds: int,
) -> None:
    check_rate_limit(f"{scope}:user:{user_id}", limit, window_seconds)


def _email_key(email: str) -> str:
    return hashlib.sha256(email.strip().lower().encode("utf-8")).hexdigest()


def check_login_lockout(email: str) -> None:
    key = _email_key(email)
    redis_client = _redis_client()
    if redis_client is not None:
        try:
            retry_after = redis_client.ttl(f"playgov:login:lock:{key}")
        except redis.exceptions.RedisError as error:
            raise HTTPException(status_code=503, detail="Rate-limit storage is unavailable.") from error
        if retry_after > 0:
            raise HTTPException(
                status_code=429,
                detail="Too many failed sign-in attempts. Try again in 15 minutes.",
                headers={"Retry-After": str(retry_after)},
            )
        return

    with _lock:
        until = _login_locks.get(key, 0)
        if until > time.time():
            raise HTTPException(
                status_code=429,
                detail="Too many failed sign-in attempts. Try again in 15 minutes.",
                headers={"Retry-After": str(max(1, int(until - time.time())))},
            )
        if until:
            _login_locks.pop(key, None)
        if len(_login_failures) > 20000:
            expired_keys = [
                failure_key for failure_key, (_, expiry) in _login_failures.items()
                if expiry <= time.time()
            ]
            for failure_key in expired_keys:
                _login_failures.pop(failure_key, None)


def record_login_failure(email: str) -> None:
    key = _email_key(email)
    now = time.time()
    redis_client = _redis_client()
    if redis_client is not None:
        script = """
        local failures = redis.call('INCR', KEYS[1])
        if failures == 1 then redis.call('EXPIRE', KEYS[1], 900) end
        if failures >= 10 then redis.call('SET', KEYS[2], '1', 'EX', 900) end
        return failures
        """
        try:
            redis_client.eval(
                script,
                2,
                f"playgov:login:fail:{key}",
                f"playgov:login:lock:{key}",
            )
        except redis.exceptions.RedisError as error:
            raise HTTPException(status_code=503, detail="Rate-limit storage is unavailable.") from error
        return

    with _lock:
        count, expires_at = _login_failures.get(key, (0, now + 900))
        if expires_at <= now:
            count, expires_at = 0, now + 900
        count += 1
        _login_failures[key] = (count, expires_at)
        if count >= 10:
            _login_locks[key] = now + 900


def clear_login_failures(email: str) -> None:
    key = _email_key(email)
    redis_client = _redis_client()
    if redis_client is not None:
        try:
            redis_client.delete(f"playgov:login:fail:{key}", f"playgov:login:lock:{key}")
        except redis.exceptions.RedisError as error:
            raise HTTPException(status_code=503, detail="Rate-limit storage is unavailable.") from error
        return
    with _lock:
        _login_failures.pop(key, None)
        _login_locks.pop(key, None)
