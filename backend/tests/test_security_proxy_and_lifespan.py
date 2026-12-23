"""可信代理客户端 IP 解析、限流防伪造与 FastAPI lifespan 回归测试。

全部复用 conftest.py 的离线配置/数据库/LLM 替身，不连接真实 MySQL、Redis 或外网。
"""
import asyncio

import pytest
from fastapi.testclient import TestClient
from starlette.requests import Request

import app.main as main_module
from app.core import rate_limit, redis_client
from app.core.config import settings
from app.core.observability import get_client_ip


def make_request(peer: str | None, headers: dict[str, str] | None = None) -> Request:
    raw_headers = [
        (name.lower().encode("latin-1"), value.encode("latin-1"))
        for name, value in (headers or {}).items()
    ]
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "GET",
        "scheme": "http",
        "path": "/",
        "raw_path": b"/",
        "query_string": b"",
        "headers": raw_headers,
        "client": (peer, 40000) if peer is not None else None,
        "server": ("testserver", 80),
    }
    return Request(scope)


@pytest.fixture(autouse=True)
def _reset_proxy_settings(monkeypatch):
    """隔离测试替身缺失的新配置项：默认开启转发头信任但仅信任私有/回环对端。"""
    monkeypatch.setattr(settings, "TRUST_PROXY_HEADERS", True, raising=False)
    monkeypatch.setattr(settings, "TRUSTED_PROXY_IPS", "", raising=False)
    rate_limit.reset_rate_limit_state()
    redis_client.reset_redis_client()
    yield
    rate_limit.reset_rate_limit_state()
    redis_client.reset_redis_client()


# ---------------------------------------------------------------- get_client_ip


def test_direct_public_peer_ignores_spoofed_headers():
    request = make_request(
        "203.0.113.10",
        {"X-Real-IP": "198.51.100.1", "X-Forwarded-For": "198.51.100.2, 10.0.0.1"},
    )
    assert get_client_ip(request) == "203.0.113.10"


def test_direct_public_peer_without_headers_returns_peer():
    assert get_client_ip(make_request("8.8.8.8")) == "8.8.8.8"


@pytest.mark.parametrize("peer", ["127.0.0.1", "172.18.0.5", "10.1.2.3", "192.168.1.20", "::1", "fd00::1"])
def test_loopback_and_private_peer_honors_real_ip(peer):
    request = make_request(peer, {"X-Real-IP": "198.51.100.7"})
    assert get_client_ip(request) == "198.51.100.7"


def test_trusted_proxy_falls_back_to_first_forwarded_for_entry():
    request = make_request("172.18.0.5", {"X-Forwarded-For": " 198.51.100.8 , 172.18.0.1"})
    assert get_client_ip(request) == "198.51.100.8"


def test_trusted_proxy_real_ip_precedes_forwarded_for():
    request = make_request(
        "172.18.0.5",
        {"X-Real-IP": "198.51.100.9", "X-Forwarded-For": "198.51.100.10"},
    )
    assert get_client_ip(request) == "198.51.100.9"


def test_trusted_proxy_without_forwarded_headers_returns_peer():
    assert get_client_ip(make_request("172.18.0.5")) == "172.18.0.5"


def test_invalid_forwarded_headers_are_ignored():
    request = make_request(
        "172.18.0.5", {"X-Real-IP": "not-an-ip", "X-Forwarded-For": "evil.example, 127.0.0.1"}
    )
    assert get_client_ip(request) == "172.18.0.5"


def test_invalid_real_ip_falls_back_to_valid_forwarded_for():
    request = make_request("172.18.0.5", {"X-Real-IP": "bad<script>", "X-Forwarded-For": "198.51.100.11"})
    assert get_client_ip(request) == "198.51.100.11"


def test_public_peer_even_with_invalid_headers_returns_peer():
    request = make_request("203.0.113.10", {"X-Real-IP": "bad", "X-Forwarded-For": "bad"})
    assert get_client_ip(request) == "203.0.113.10"


def test_invalid_peer_is_not_trusted_and_headers_ignored():
    request = make_request("testclient", {"X-Real-IP": "198.51.100.12"})
    assert get_client_ip(request) == "unknown"


def test_missing_client_ignores_headers():
    request = make_request(None, {"X-Real-IP": "198.51.100.13"})
    assert get_client_ip(request) == "unknown"


def test_explicit_trusted_proxy_cidr_allows_public_peer(monkeypatch):
    monkeypatch.setattr(settings, "TRUSTED_PROXY_IPS", "198.51.100.0/24", raising=False)
    trusted = make_request("198.51.100.20", {"X-Real-IP": "203.0.113.77"})
    assert get_client_ip(trusted) == "203.0.113.77"
    untrusted = make_request("203.0.113.20", {"X-Real-IP": "203.0.113.77"})
    assert get_client_ip(untrusted) == "203.0.113.20"


def test_explicit_trusted_proxy_single_ip_and_invalid_entries(monkeypatch):
    monkeypatch.setattr(
        settings,
        "TRUSTED_PROXY_IPS",
        " garbage ,\n 198.51.100.21 , invalid/cidr ",
        raising=False,
    )
    trusted = make_request("198.51.100.21", {"X-Real-IP": "203.0.113.88"})
    assert get_client_ip(trusted) == "203.0.113.88"
    untrusted = make_request("198.51.100.22", {"X-Real-IP": "203.0.113.88"})
    assert get_client_ip(untrusted) == "198.51.100.22"


def test_trusted_proxy_disabled_ignores_headers_for_all_peers(monkeypatch):
    monkeypatch.setattr(settings, "TRUST_PROXY_HEADERS", False, raising=False)
    monkeypatch.setattr(settings, "TRUSTED_PROXY_IPS", "198.51.100.0/24", raising=False)
    for peer in ("127.0.0.1", "172.18.0.5", "198.51.100.20"):
        request = make_request(peer, {"X-Real-IP": "203.0.113.99", "X-Forwarded-For": "203.0.113.98"})
        assert get_client_ip(request) == peer


def test_missing_proxy_settings_uses_safe_defaults(monkeypatch):
    monkeypatch.delattr(settings, "TRUST_PROXY_HEADERS", raising=False)
    monkeypatch.delattr(settings, "TRUSTED_PROXY_IPS", raising=False)
    assert get_client_ip(make_request("172.18.0.5", {"X-Real-IP": "198.51.100.30"})) == "198.51.100.30"
    assert (
        get_client_ip(make_request("203.0.113.30", {"X-Real-IP": "198.51.100.30"}))
        == "203.0.113.30"
    )


# ---------------------------------------------------------------- 限流集成


@pytest.fixture
def enable_single_request_limit(monkeypatch):
    monkeypatch.setattr(settings, "RATE_LIMIT_ENABLED", True, raising=False)
    monkeypatch.setattr(settings, "RATE_LIMIT_DEFAULT_PER_MIN", 1, raising=False)
    monkeypatch.setattr(settings, "REDIS_URL", "", raising=False)
    monkeypatch.setattr(rate_limit, "get_redis", lambda: None)


def test_public_peer_cannot_bypass_rate_limit_with_spoofed_real_ip(enable_single_request_limit):
    with TestClient(main_module.app, client=("203.0.113.9", 40000)) as client:
        first = client.get("/api/v1/ping", headers={"X-Real-IP": "198.51.100.1"})
        second = client.get("/api/v1/ping", headers={"X-Real-IP": "198.51.100.2"})
    assert first.status_code == 200
    assert second.status_code == 429
    assert second.headers["x-ratelimit-backend"] == "memory"


def test_trusted_private_peer_rate_limits_per_forwarded_client_ip(enable_single_request_limit):
    with TestClient(main_module.app, client=("172.18.0.5", 40000)) as client:
        first = client.get("/api/v1/ping", headers={"X-Real-IP": "198.51.100.1"})
        second = client.get("/api/v1/ping", headers={"X-Real-IP": "198.51.100.2"})
        third = client.get("/api/v1/ping", headers={"X-Real-IP": "198.51.100.1"})
    assert first.status_code == 200
    assert second.status_code == 200
    assert third.status_code == 429


def test_trusted_proxy_disabled_rate_limits_by_private_peer(monkeypatch, enable_single_request_limit):
    monkeypatch.setattr(settings, "TRUST_PROXY_HEADERS", False, raising=False)
    with TestClient(main_module.app, client=("172.18.0.5", 40000)) as client:
        first = client.get("/api/v1/ping", headers={"X-Real-IP": "198.51.100.1"})
        second = client.get("/api/v1/ping", headers={"X-Real-IP": "198.51.100.2"})
    assert first.status_code == 200
    assert second.status_code == 429


# ---------------------------------------------------------------- lifespan


def test_app_registers_lifespan_without_legacy_on_event():
    assert main_module.app.router.lifespan_context is not None
    assert not main_module.app.router.on_startup
    assert not main_module.app.router.on_shutdown


def test_lifespan_runs_startup_then_shutdown_in_order(monkeypatch):
    calls: list[str] = []
    monkeypatch.setattr(main_module, "verify_db_ready", lambda *a, **k: calls.append("verify"))
    monkeypatch.setattr(main_module, "seed_admin", lambda: calls.append("seed_admin"))
    monkeypatch.setattr(main_module, "close_redis", lambda: calls.append("close_redis"))

    async def run():
        async with main_module.lifespan(main_module.app):
            calls.append("running")

    asyncio.run(run())
    assert calls == ["verify", "seed_admin", "running", "close_redis"]


def test_lifespan_closes_redis_when_request_raises(monkeypatch):
    calls: list[str] = []
    monkeypatch.setattr(main_module, "verify_db_ready", lambda *a, **k: calls.append("verify"))
    monkeypatch.setattr(main_module, "seed_admin", lambda: calls.append("seed_admin"))
    monkeypatch.setattr(main_module, "close_redis", lambda: calls.append("close_redis"))

    async def run():
        with pytest.raises(RuntimeError, match="BOOM"):
            async with main_module.lifespan(main_module.app):
                raise RuntimeError("BOOM")

    asyncio.run(run())
    assert calls == ["verify", "seed_admin", "close_redis"]


def test_testclient_context_runs_lifespan(monkeypatch):
    calls: list[str] = []
    monkeypatch.setattr(main_module, "verify_db_ready", lambda *a, **k: calls.append("verify"))
    monkeypatch.setattr(main_module, "seed_admin", lambda: calls.append("seed_admin"))
    monkeypatch.setattr(main_module, "close_redis", lambda: calls.append("close_redis"))

    with TestClient(main_module.app) as client:
        assert client.get("/").status_code == 200
        assert calls == ["verify", "seed_admin"]
    assert calls == ["verify", "seed_admin", "close_redis"]


def test_seed_admin_is_noop_without_session_factory(monkeypatch):
    monkeypatch.setattr(main_module, "SessionLocal", None)
    main_module.seed_admin()  # 不应抛错
