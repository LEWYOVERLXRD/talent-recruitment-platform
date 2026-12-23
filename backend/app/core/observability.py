"""生产级可观测性：请求追踪、安全响应头、结构化 JSON 访问日志与 Prometheus 指标。

- 所有新配置项通过 ``getattr(settings, ..., default)`` 读取，兼容测试配置替身；
- 日志严禁记录 Authorization / Cookie / 密码 / Token / 简历正文等敏感信息；
- Prometheus 指标注册到独立 ``CollectorRegistry``，避免重复注册冲突。
"""
from __future__ import annotations

import ipaddress
import json
import logging
import re
import time
import uuid
from contextvars import ContextVar
from datetime import datetime, timezone
from typing import Any

from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Histogram,
    generate_latest,
)
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from app.core.config import settings

request_id_ctx: ContextVar[str] = ContextVar("request_id", default="-")

_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
_KNOWN_METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"}

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
}

access_logger = logging.getLogger("app.access")
if not access_logger.handlers:
    # uvicorn 默认只配置 uvicorn.* logger，root 未挂 handler 时 INFO 级 app.access 会被丢弃；
    # 因此为访问日志单独挂载标准输出 handler，保证容器日志中稳定输出单行 JSON。
    _access_handler = logging.StreamHandler()
    _access_handler.setFormatter(logging.Formatter("%(message)s"))
    access_logger.addHandler(_access_handler)
    access_logger.setLevel(logging.INFO)
    access_logger.propagate = False

METRICS_CONTENT_TYPE = CONTENT_TYPE_LATEST

# 独立注册表：不污染全局 REGISTRY，也不会因模块重复加载而重复注册
REGISTRY = CollectorRegistry()

HTTP_REQUESTS_TOTAL = Counter(
    "http_requests_total",
    "Total HTTP requests",
    ["method", "route", "status_code"],
    registry=REGISTRY,
)
HTTP_REQUEST_DURATION_SECONDS = Histogram(
    "http_request_duration_seconds",
    "HTTP request latency in seconds",
    ["method", "route"],
    registry=REGISTRY,
)
LLM_REQUESTS_TOTAL = Counter(
    "llm_requests_total",
    "Total LLM attempts by model, status and fallback flag",
    ["model", "status", "is_fallback"],
    registry=REGISTRY,
)
LLM_REQUEST_DURATION_SECONDS = Histogram(
    "llm_request_duration_seconds",
    "LLM attempt latency in seconds by model",
    ["model"],
    registry=REGISTRY,
)
RATE_LIMIT_HITS_TOTAL = Counter(
    "rate_limit_hits_total",
    "Total rate limit rejections by bucket and backend",
    ["bucket", "backend"],
    registry=REGISTRY,
)
EMBED_CACHE_OPS_TOTAL = Counter(
    "embed_cache_ops_total",
    "Total embedding cache operations by tier and result",
    ["tier", "result"],
    registry=REGISTRY,
)


def _label(value: Any, default: str = "unknown", max_len: int = 128) -> str:
    text = str(value if value is not None else "").strip()
    if not text:
        return default
    return text[:max_len]


def record_llm_call(
    *,
    model: str,
    status: str,
    is_fallback: bool = False,
    duration_seconds: float = 0.0,
) -> None:
    """记录一次模型尝试的结果与耗时；指标异常不得影响业务调用。"""
    try:
        model_label = _label(model)
        status_label = _label(status)
        LLM_REQUESTS_TOTAL.labels(
            model=model_label,
            status=status_label,
            is_fallback="true" if is_fallback else "false",
        ).inc()
        LLM_REQUEST_DURATION_SECONDS.labels(model=model_label).observe(
            max(0.0, float(duration_seconds))
        )
    except Exception:  # noqa: BLE001
        pass


def record_rate_limit_hit(bucket: str, backend: str) -> None:
    try:
        RATE_LIMIT_HITS_TOTAL.labels(
            bucket=_label(bucket), backend=_label(backend)
        ).inc()
    except Exception:  # noqa: BLE001
        pass


def record_embed_cache(tier: str, result: str) -> None:
    try:
        EMBED_CACHE_OPS_TOTAL.labels(
            tier=_label(tier), result=_label(result)
        ).inc()
    except Exception:  # noqa: BLE001
        pass


def render_metrics() -> str:
    return generate_latest(REGISTRY).decode("utf-8")


def _parse_ip_literal(value: str | None):
    """解析单个 IP 字面量；非法内容返回 None（忽略 X-Forwarded-For 中的端口/垃圾内容）。"""
    text = (value or "").strip()
    if not text:
        return None
    try:
        return ipaddress.ip_address(text)
    except ValueError:
        return None


def _trusted_proxy_networks() -> list:
    """解析 TRUSTED_PROXY_IPS（逗号/换行分隔的 IP 或 CIDR）；非法条目静默忽略。"""
    raw = getattr(settings, "TRUSTED_PROXY_IPS", "") or ""
    if isinstance(raw, (list, tuple, set)):
        parts = [str(item) for item in raw]
    else:
        parts = str(raw).replace("\n", ",").split(",")
    networks = []
    for part in parts:
        item = part.strip()
        if not item:
            continue
        try:
            networks.append(ipaddress.ip_network(item, strict=False))
        except ValueError:
            continue
    return networks


# 默认可信直连对端：回环与 RFC1918 / IPv6 ULA / 链路本地网段（典型 Docker 内网 Nginx）。
# 显式列举网段而非使用 ipaddress.is_private，避免把文档/测试保留网段误判为内网。
_DEFAULT_TRUSTED_PROXY_NETWORKS = tuple(
    ipaddress.ip_network(cidr)
    for cidr in (
        "127.0.0.0/8",
        "::1/128",
        "10.0.0.0/8",
        "172.16.0.0/12",
        "192.168.0.0/16",
        "169.254.0.0/16",
        "fc00::/7",
        "fe80::/10",
    )
)


def _is_trusted_proxy_peer(peer, networks: list) -> bool:
    """判断直连对端是否可信：回环/私有网段，或显式列入 TRUSTED_PROXY_IPS。

    仅当 TRUST_PROXY_HEADERS 未显式关闭时生效；直接暴露公网的后端收到的
    对端地址是公网 IP，不会被默认信任，从而无法伪造转发头绕过限流。
    """
    if peer is None:
        return False
    if not bool(getattr(settings, "TRUST_PROXY_HEADERS", True)):
        return False
    if peer.is_loopback:
        return True
    for network in (*_DEFAULT_TRUSTED_PROXY_NETWORKS, *networks):
        if peer.version == network.version and peer in network:
            return True
    return False


def _forwarded_client_ip(request: Request):
    """从可信代理写入的转发头中提取第一个合法客户端 IP；非法值忽略。"""
    real_ip = _parse_ip_literal(request.headers.get("x-real-ip"))
    if real_ip is not None:
        return real_ip
    forwarded = (request.headers.get("x-forwarded-for") or "").strip()
    if forwarded:
        # 只取最左侧（原始客户端）一项，不扫描整条链，避免攻击者拼接多项注入。
        return _parse_ip_literal(forwarded.split(",")[0])
    return None


def get_client_ip(request: Request) -> str:
    """解析客户端 IP，防止直连后端时伪造转发头绕过限流。

    规则：
    - 只有当直连对端 ``request.client.host`` 属于回环/私有网段，或显式列入
      ``TRUSTED_PROXY_IPS``（且 ``TRUST_PROXY_HEADERS`` 未关闭）时，才采信
      反向代理写入的 ``X-Real-IP`` / ``X-Forwarded-For``（仅采纳合法 IP 字面量）；
    - 否则忽略任何转发头，直接返回对端地址；
    - 对端地址不可解析（如测试客户端占位符）时返回 ``"unknown"``。
    """
    peer = _parse_ip_literal(request.client.host if request.client else None)
    if peer is not None and _is_trusted_proxy_peer(peer, _trusted_proxy_networks()):
        forwarded_ip = _forwarded_client_ip(request)
        if forwarded_ip is not None:
            return str(forwarded_ip)
    if peer is not None:
        return str(peer)
    return "unknown"


def _normalize_method(method: str) -> str:
    upper = (method or "").upper()
    return upper if upper in _KNOWN_METHODS else "OTHER"


def _route_template(request: Request) -> str:
    """取匹配到的路由模板（如 /api/v1/jobs/{job_id}），避免高基数标签。"""
    # FastAPI 0.141+ 通过 include_router 挂载的路由，其原始 route.path 不含前缀，
    # 完整带前缀模板保存在 fastapi scope 的 effective_route_context 中。
    fastapi_scope = request.scope.get("fastapi")
    if isinstance(fastapi_scope, dict):
        context = fastapi_scope.get("effective_route_context")
        path = getattr(context, "path", None) if context is not None else None
        if isinstance(path, str) and path:
            return path
    route = request.scope.get("route")
    path = getattr(route, "path_format", None) or getattr(route, "path", None)
    if isinstance(path, str) and path:
        return path
    return "unmatched"


class ObservabilityMiddleware(BaseHTTPMiddleware):
    """X-Request-ID 全链路追踪 + 安全响应头 + 结构化访问日志 + HTTP 指标。"""

    async def dispatch(self, request: Request, call_next):
        raw_id = (request.headers.get("x-request-id") or "").strip()
        if _REQUEST_ID_RE.fullmatch(raw_id):
            request_id = raw_id
        else:
            request_id = uuid.uuid4().hex
        token = request_id_ctx.set(request_id)
        started = time.perf_counter()
        status_code = 500
        response: Response | None = None
        try:
            response = await call_next(request)
            status_code = response.status_code
        finally:
            elapsed = time.perf_counter() - started
            route = _route_template(request)
            method = _normalize_method(request.method)
            try:
                HTTP_REQUESTS_TOTAL.labels(
                    method=method, route=route, status_code=str(status_code)
                ).inc()
                HTTP_REQUEST_DURATION_SECONDS.labels(
                    method=method, route=route
                ).observe(max(0.0, elapsed))
            except Exception:  # noqa: BLE001
                pass
            if getattr(settings, "STRUCTURED_LOG_ENABLED", True):
                record = {
                    "ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds")
                    .replace("+00:00", "Z"),
                    "level": "ERROR" if status_code >= 500 else "INFO",
                    "event": "http_request",
                    "request_id": request_id,
                    "method": request.method,
                    "path": request.url.path,
                    "route": route,
                    "status_code": status_code,
                    "latency_ms": round(elapsed * 1000.0, 2),
                    "client_ip": get_client_ip(request),
                }
                access_logger.info(json.dumps(record, ensure_ascii=False, separators=(",", ":")))
            request_id_ctx.reset(token)

        if response is not None:
            if "x-request-id" not in response.headers:
                response.headers["X-Request-ID"] = request_id
            for name, value in SECURITY_HEADERS.items():
                if name not in response.headers:
                    response.headers[name] = value
        return response
