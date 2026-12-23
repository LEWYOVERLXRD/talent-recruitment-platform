"""Redis 客户端封装：惰性创建 + 优雅降级。

- 未配置 ``REDIS_URL``、未安装 ``redis`` 包或连接/调用异常时，所有入口均返回
  ``None`` 或错误状态，绝不抛错阻断业务；
- 所有配置读取均使用 ``getattr(settings, ..., default)``，兼容测试环境的
  ``SimpleNamespace`` 配置替身。
"""
from __future__ import annotations

import logging
import threading
import time
from typing import Any

from app.core.config import settings

logger = logging.getLogger(__name__)

_client: Any = None
_lock = threading.Lock()


def _redis_url() -> str:
    return str(getattr(settings, "REDIS_URL", "") or "").strip()


def _socket_timeout() -> float:
    try:
        timeout = float(getattr(settings, "REDIS_SOCKET_TIMEOUT_SECONDS", 1.5))
    except (TypeError, ValueError):
        return 1.5
    return timeout if timeout > 0 else 1.5


def get_redis() -> Any:
    """惰性获取 Redis 客户端；任何异常均返回 None（自动降级内存模式）。"""
    global _client
    if not _redis_url():
        return None
    if _client is not None:
        return _client
    with _lock:
        if _client is not None:
            return _client
        try:
            import redis  # 延迟导入：未安装时自动降级
            timeout = _socket_timeout()
            _client = redis.Redis.from_url(
                _redis_url(),
                socket_connect_timeout=timeout,
                socket_timeout=timeout,
                decode_responses=True,
            )
        except Exception as exc:  # noqa: BLE001 - 任何初始化异常都不得阻断业务
            logger.warning("[redis] 客户端初始化失败，自动降级：%s", type(exc).__name__)
            _client = None
        return _client


def ping_redis() -> dict:
    """探活 Redis：disabled / ok / error 三种状态，不抛异常。"""
    if not _redis_url():
        return {"status": "disabled"}
    client = get_redis()
    if client is None:
        return {"status": "error", "detail": "redis client unavailable"}
    started = time.perf_counter()
    try:
        client.ping()
    except Exception as exc:  # noqa: BLE001
        return {"status": "error", "detail": type(exc).__name__}
    latency_ms = round((time.perf_counter() - started) * 1000.0, 3)
    return {"status": "ok", "latency_ms": latency_ms}


def close_redis() -> None:
    """关闭连接池并重置单例（应用 shutdown 或单测清理时调用）。"""
    global _client
    with _lock:
        client, _client = _client, None
    if client is None:
        return
    try:
        client.close()
    except Exception:  # noqa: BLE001
        pass
    try:
        pool = getattr(client, "connection_pool", None)
        if pool is not None:
            pool.disconnect()
    except Exception:  # noqa: BLE001
        pass


def reset_redis_client() -> None:
    """单元测试用：与 close_redis 等价，确保单例状态隔离。"""
    close_redis()
