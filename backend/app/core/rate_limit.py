"""滑动窗口限流：Redis Lua 原子实现 + 进程内内存自动降级。

分桶策略（仅作用于 ``/api/v1/``）：
- ``login``：登录与找回密码相关端点，按客户端 IP；
- ``ai``：AI 写请求（match-analysis / interview-questions / recall / skills extract），
  按客户端 IP + 归一化端点维度；
- ``default``：其余 API 请求，按客户端 IP。

``RATE_LIMIT_ENABLED`` 通过 ``getattr(settings, "RATE_LIMIT_ENABLED", False)`` 读取，
测试替身缺省为关闭，避免既有隔离测试被 429 误杀。
"""
from __future__ import annotations

import logging
import math
import threading
import time
import uuid
from collections import deque
from typing import Any

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

from app.core.config import settings
from app.core.observability import get_client_ip, record_rate_limit_hit
from app.core.redis_client import get_redis

logger = logging.getLogger(__name__)

_WINDOW_SECONDS = 60
_MEMORY_MAX_BUCKETS = 10000

# 单条 Lua 脚本：清理窗口外时间戳 → 统计 → 未超限则写入唯一成员并设置过期
_SLIDING_WINDOW_LUA = """
local key = KEYS[1]
local now = tonumber(ARGV[1])
local window_ms = tonumber(ARGV[2])
local limit = tonumber(ARGV[3])
local member = ARGV[4]

redis.call('ZREMRANGEBYSCORE', key, '-inf', now - window_ms)
local count = redis.call('ZCARD', key)
if count >= limit then
    local oldest = redis.call('ZRANGE', key, 0, 0, 'WITHSCORES')
    local retry_ms = window_ms
    if oldest and oldest[2] then
        retry_ms = (tonumber(oldest[2]) + window_ms) - now
        if retry_ms < 1000 then retry_ms = 1000 end
    end
    return {0, 0, math.ceil(retry_ms / 1000)}
end
redis.call('ZADD', key, now, member)
redis.call('PEXPIRE', key, window_ms)
return {1, limit - count - 1, 0}
"""

_memory_buckets: dict[str, deque] = {}
_memory_lock = threading.Lock()

_BYPASS_PREFIXES = ("/healthz", "/metrics", "/docs", "/static")


def _api_prefix() -> str:
    prefix = str(getattr(settings, "API_V1_STR", "/api/v1") or "/api/v1").rstrip("/")
    return prefix or "/api/v1"


def _limit_for(bucket: str) -> int:
    defaults = {
        "login": ("RATE_LIMIT_LOGIN_PER_MIN", 20),
        "ai": ("RATE_LIMIT_AI_PER_MIN", 15),
        "default": ("RATE_LIMIT_DEFAULT_PER_MIN", 180),
    }
    name, fallback = defaults.get(bucket, defaults["default"])
    try:
        value = int(getattr(settings, name, fallback))
    except (TypeError, ValueError):
        value = fallback
    return max(1, value)


def classify_bucket(method: str, path: str) -> tuple[str, str]:
    """返回 (bucket, scope)；scope 用于分桶键，避免动态路径造成键爆炸。"""
    upper = (method or "").upper()
    if path == "/api/v1/auth/login" or path.startswith("/api/v1/auth/password") \
            or "/auth/forgot-password" in path or "/auth/reset-password" in path \
            or "forgot-password" in path or "reset-password" in path:
        return "login", "login"
    if upper == "POST" and (
        "recall" in path
        or "interview-questions" in path
        or "extract-skills" in path
        or "skills/extract" in path
        or "match-analysis" in path
        or path == "/api/v1/matches"
    ):
        if "recall" in path:
            scope = "recall"
        elif "interview-questions" in path:
            scope = "interview-questions"
        elif "extract-skills" in path or "skills/extract" in path:
            scope = "skills-extract"
        else:
            scope = "match-analysis"
        return "ai", scope
    return "default", "api"


def _memory_hit(key: str, limit: int, window_seconds: int) -> tuple[bool, int, int]:
    """线程安全的内存 deque 滑动窗口，返回 (allowed, remaining, retry_after_sec)。"""
    now = time.time()
    cutoff = now - window_seconds
    with _memory_lock:
        window = _memory_buckets.get(key)
        if window is None:
            if len(_memory_buckets) >= _MEMORY_MAX_BUCKETS:
                _prune_memory_buckets(cutoff)
            window = deque()
            _memory_buckets[key] = window
        while window and window[0] <= cutoff:
            window.popleft()
        if len(window) >= limit:
            retry_after = max(1, int(math.ceil(window[0] + window_seconds - now)))
            return False, 0, retry_after
        window.append(now)
        return True, max(0, limit - len(window)), 0


def _prune_memory_buckets(cutoff: float) -> None:
    # 调用方已持有锁：清理空/过期窗口，必要时淘汰最旧键
    stale = [k for k, dq in _memory_buckets.items() if not dq or dq[-1] <= cutoff]
    for key in stale:
        del _memory_buckets[key]
    while len(_memory_buckets) >= _MEMORY_MAX_BUCKETS:
        _memory_buckets.pop(next(iter(_memory_buckets)))


def check_rate_limit(
    bucket: str, scope: str, limit: int, window_seconds: int = _WINDOW_SECONDS
) -> tuple[bool, int, int, str]:
    """执行一次滑动窗口判定，返回 (allowed, remaining, retry_after_sec, backend)。"""
    key = f"ratelimit:v1:{bucket}:{scope}"
    client = get_redis()
    if client is not None:
        try:
            now_ms = int(time.time() * 1000)
            member = f"{now_ms}:{uuid.uuid4().hex}"
            result = client.eval(
                _SLIDING_WINDOW_LUA,
                1,
                key,
                now_ms,
                int(window_seconds * 1000),
                int(limit),
                member,
            )
            allowed = int(result[0])
            remaining = int(result[1])
            retry_after = int(result[2])
            return allowed == 1, max(0, remaining), max(0, retry_after), "redis"
        except Exception as exc:  # noqa: BLE001 - Redis 故障自动降级内存
            logger.warning(
                "[rate_limit] Redis 限流调用失败，自动降级进程内内存窗口：%s",
                type(exc).__name__,
            )
    allowed, remaining, retry_after = _memory_hit(key, limit, window_seconds)
    return allowed, remaining, retry_after, "memory"


def reset_rate_limit_state() -> None:
    """单元测试用：清空进程内滑动窗口状态。"""
    with _memory_lock:
        _memory_buckets.clear()


def _is_bypassed(method: str, path: str) -> bool:
    if method.upper() == "OPTIONS":
        return True
    if any(path == prefix or path.startswith(prefix + "/") for prefix in _BYPASS_PREFIXES):
        return True
    prefix = _api_prefix()
    if path == f"{prefix}/openapi.json":
        return True
    return not (path == prefix or path.startswith(prefix + "/"))


class RateLimitMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        if not getattr(settings, "RATE_LIMIT_ENABLED", False):
            return await call_next(request)
        path = request.url.path
        method = request.method
        if _is_bypassed(method, path):
            return await call_next(request)

        bucket, scope = classify_bucket(method, path)
        limit = _limit_for(bucket)
        if bucket == "ai":
            client_scope = f"{get_client_ip(request)}:{scope}"
        else:
            client_scope = get_client_ip(request)

        allowed, remaining, retry_after, backend = check_rate_limit(
            bucket, client_scope, limit
        )
        if not allowed:
            record_rate_limit_hit(bucket, backend)
            return JSONResponse(
                status_code=429,
                content={"detail": "请求过于频繁，请稍后再试"},
                headers={
                    "Retry-After": str(max(1, retry_after)),
                    "X-RateLimit-Limit": str(limit),
                    "X-RateLimit-Remaining": "0",
                    "X-RateLimit-Backend": backend,
                },
            )
        response = await call_next(request)
        response.headers["X-RateLimit-Limit"] = str(limit)
        response.headers["X-RateLimit-Remaining"] = str(remaining)
        response.headers["X-RateLimit-Backend"] = backend
        return response
