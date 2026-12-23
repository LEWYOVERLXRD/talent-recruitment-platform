"""生产级可观测性与防护隔离测试：请求追踪、安全头、/healthz、/metrics、限流与 L2 向量缓存。

全部测试复用 conftest.py 的离线配置/数据库/LLM 替身，不连接真实 MySQL、Redis 或外网。
"""
import hashlib
import importlib.util
import json
import re
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from openai import APITimeoutError, OpenAIError
from fastapi import HTTPException
from fastapi.testclient import TestClient

import app.main as main_module
from app.core import observability, rate_limit, redis_client
from app.core.config import settings
from app.core.observability import REGISTRY
from app.main import app as main_app
from app.services import recall_service

_HEX32 = re.compile(r"[0-9a-f]{32}")


def _metric(name: str, labels: dict | None = None) -> float:
    return float(REGISTRY.get_sample_value(name, labels or {}) or 0.0)


@pytest.fixture(autouse=True)
def _reset_runtime_state():
    rate_limit.reset_rate_limit_state()
    redis_client.reset_redis_client()
    recall_service._EMBED_CACHE.clear()
    yield
    rate_limit.reset_rate_limit_state()
    redis_client.reset_redis_client()
    recall_service._EMBED_CACHE.clear()


@pytest.fixture
def client():
    return TestClient(main_app)


@pytest.fixture
def enable_rate_limit(monkeypatch):
    monkeypatch.setattr(settings, "RATE_LIMIT_ENABLED", True, raising=False)
    monkeypatch.setattr(settings, "RATE_LIMIT_DEFAULT_PER_MIN", 180, raising=False)
    monkeypatch.setattr(settings, "RATE_LIMIT_LOGIN_PER_MIN", 20, raising=False)
    monkeypatch.setattr(settings, "RATE_LIMIT_AI_PER_MIN", 15, raising=False)


class _FakeSession:
    def __init__(self, error: Exception | None = None):
        self.error = error
        self.closed = False

    def execute(self, _statement):
        if self.error is not None:
            raise self.error
        return None

    def close(self):
        self.closed = True


class _FakeRedis:
    """可编程 Redis 替身：eval 返回指定结果或抛异常。"""

    def __init__(self, result=None, error: Exception | None = None):
        self.result = result
        self.error = error
        self.calls: list[tuple] = []

    def eval(self, *args):
        self.calls.append(args)
        if self.error is not None:
            raise self.error
        return self.result


# ---------------------------------------------------------------- 1. X-Request-ID 与安全响应头


def test_request_id_generated_when_missing(client):
    response = client.get("/")
    assert response.status_code == 200
    assert _HEX32.fullmatch(response.headers["x-request-id"])


def test_valid_request_id_is_propagated(client):
    supplied = "trace-abc_123.XYZ"
    response = client.get("/", headers={"X-Request-ID": supplied})
    assert response.headers["x-request-id"] == supplied


@pytest.mark.parametrize("supplied", ["bad id with space", "bad<script>", "x" * 65, "a/b"])
def test_invalid_request_id_is_rejected_and_regenerated(client, supplied):
    response = client.get("/", headers={"X-Request-ID": supplied})
    generated = response.headers["x-request-id"]
    assert generated != supplied
    assert _HEX32.fullmatch(generated)


def test_security_headers_present_and_not_overridden(client):
    response = client.get("/")
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == "strict-origin-when-cross-origin"


def test_structured_access_log_json_has_no_sensitive_headers(client):
    import logging

    records = []
    handler = logging.Handler()
    handler.emit = records.append
    observability.access_logger.addHandler(handler)
    try:
        response = client.get(
            "/api/v1/ping",
            headers={
                "Authorization": "Bearer SECRET_TOKEN_XYZ",
                "Cookie": "session=SECRET_COOKIE",
            },
        )
    finally:
        observability.access_logger.removeHandler(handler)
    assert response.status_code == 200
    assert len(records) == 1
    line = records[0].getMessage()
    assert "\n" not in line
    entry = json.loads(line)
    assert entry["event"] == "http_request"
    assert entry["method"] == "GET"
    assert entry["route"] == "/api/v1/ping"
    assert entry["status_code"] == 200
    assert entry["request_id"] and entry["client_ip"]
    assert "SECRET_TOKEN_XYZ" not in line and "SECRET_COOKIE" not in line
    assert "authorization" not in line.lower() and "cookie" not in line.lower()


# ---------------------------------------------------------------- 2. /healthz


def test_healthz_mysql_ok_redis_disabled(client, monkeypatch):
    session = _FakeSession()
    monkeypatch.setattr(main_module, "SessionLocal", lambda: session)
    monkeypatch.setattr(main_module, "ping_redis", lambda: {"status": "disabled"})
    response = client.get("/healthz")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["checks"]["mysql"]["status"] == "ok"
    assert isinstance(body["checks"]["mysql"]["latency_ms"], (int, float))
    assert body["checks"]["redis"] == {"status": "disabled"}
    assert session.closed is True


def test_healthz_mysql_ok_redis_mocked_ok(client, monkeypatch):
    monkeypatch.setattr(main_module, "SessionLocal", lambda: _FakeSession())
    monkeypatch.setattr(
        main_module, "ping_redis", lambda: {"status": "ok", "latency_ms": 0.4}
    )
    response = client.get("/healthz")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["checks"]["redis"] == {"status": "ok", "latency_ms": 0.4}


def test_healthz_redis_error_degrades_but_returns_200(client, monkeypatch):
    monkeypatch.setattr(main_module, "SessionLocal", lambda: _FakeSession())
    monkeypatch.setattr(
        main_module, "ping_redis", lambda: {"status": "error", "detail": "ConnectionError"}
    )
    response = client.get("/healthz")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "degraded"
    assert body["checks"]["mysql"]["status"] == "ok"
    assert body["checks"]["redis"]["status"] == "error"


def test_healthz_mysql_failure_returns_503(client, monkeypatch):
    monkeypatch.setattr(main_module, "SessionLocal", lambda: _FakeSession(RuntimeError("DB_DOWN")))
    monkeypatch.setattr(
        main_module, "ping_redis", lambda: {"status": "ok", "latency_ms": 0.1}
    )
    response = client.get("/healthz")
    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "degraded"
    assert body["checks"]["mysql"]["status"] == "error"
    assert body["checks"]["mysql"]["detail"] == "RuntimeError"


# ---------------------------------------------------------------- 3. /metrics


def test_metrics_endpoint_exposes_prometheus_text(client):
    client.get("/")
    response = client.get("/metrics")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/plain")
    body = response.text
    for name in (
        "http_requests_total",
        "http_request_duration_seconds",
        "llm_requests_total",
        "llm_request_duration_seconds",
        "rate_limit_hits_total",
        "embed_cache_ops_total",
    ):
        assert name in body
    assert 'http_requests_total{' in body
    assert 'route="/"' in body


# ---------------------------------------------------------------- 4. 滑动窗口限流


def test_bucket_classification():
    assert rate_limit.classify_bucket("POST", "/api/v1/auth/login") == ("login", "login")
    assert rate_limit.classify_bucket("POST", "/api/v1/auth/password/reset")[0] == "login"
    assert rate_limit.classify_bucket("POST", "/api/v1/auth/forgot-password")[0] == "login"
    assert rate_limit.classify_bucket("POST", "/api/v1/jobs/10/recall-candidates") == ("ai", "recall")
    assert rate_limit.classify_bucket("POST", "/api/v1/matches") == ("ai", "match-analysis")
    assert rate_limit.classify_bucket(
        "POST", "/api/v1/recommendations/5/interview-questions"
    ) == ("ai", "interview-questions")
    assert rate_limit.classify_bucket("POST", "/api/v1/resumes/3/extract-skills") == (
        "ai", "skills-extract"
    )
    # 读请求与其他写请求进入 default 桶
    assert rate_limit.classify_bucket("GET", "/api/v1/jobs/10/recall-candidates")[0] == "default"
    assert rate_limit.classify_bucket("POST", "/api/v1/jobs")[0] == "default"


def test_memory_fallback_rate_limit_triggers_429(client, monkeypatch, enable_rate_limit):
    monkeypatch.setattr(settings, "RATE_LIMIT_DEFAULT_PER_MIN", 2, raising=False)
    monkeypatch.setattr(settings, "REDIS_URL", "", raising=False)
    before = _metric("rate_limit_hits_total", {"bucket": "default", "backend": "memory"})

    first = client.get("/api/v1/ping")
    assert first.status_code == 200
    assert first.headers["x-ratelimit-limit"] == "2"
    assert first.headers["x-ratelimit-remaining"] == "1"
    assert first.headers["x-ratelimit-backend"] == "memory"

    second = client.get("/api/v1/ping")
    assert second.status_code == 200
    assert second.headers["x-ratelimit-remaining"] == "0"

    third = client.get("/api/v1/ping")
    assert third.status_code == 429
    assert int(third.headers["retry-after"]) >= 1
    assert third.headers["x-ratelimit-limit"] == "2"
    assert third.headers["x-ratelimit-remaining"] == "0"
    assert third.headers["x-ratelimit-backend"] == "memory"
    assert third.json() == {"detail": "请求过于频繁，请稍后再试"}
    # 外层 ObservabilityMiddleware 为 429 同样补充追踪与安全头
    assert _HEX32.fullmatch(third.headers["x-request-id"])
    assert third.headers["x-content-type-options"] == "nosniff"
    assert third.headers["x-frame-options"] == "DENY"
    assert _metric("rate_limit_hits_total", {"bucket": "default", "backend": "memory"}) == before + 1


def test_redis_lua_rate_limit_allows_and_records_headers(client, monkeypatch, enable_rate_limit):
    fake = _FakeRedis(result=[1, 4, 0])
    monkeypatch.setattr(rate_limit, "get_redis", lambda: fake)
    response = client.get("/api/v1/ping")
    assert response.status_code == 200
    assert response.headers["x-ratelimit-limit"] == "180"
    assert response.headers["x-ratelimit-remaining"] == "4"
    assert response.headers["x-ratelimit-backend"] == "redis"
    assert fake.calls, "必须调用 Redis Lua 脚本"
    script = fake.calls[0][0]
    for command in ("ZREMRANGEBYSCORE", "ZCARD", "ZADD", "PEXPIRE"):
        assert command in script
    assert fake.calls[0][2].startswith("ratelimit:v1:default:")


def test_redis_lua_rate_limit_denied_returns_429(client, monkeypatch, enable_rate_limit):
    fake = _FakeRedis(result=[0, 0, 37])
    monkeypatch.setattr(rate_limit, "get_redis", lambda: fake)
    before = _metric("rate_limit_hits_total", {"bucket": "login", "backend": "redis"})
    response = client.post("/api/v1/auth/login", json={"username": "u", "password": "p"})
    assert response.status_code == 429
    assert response.headers["retry-after"] == "37"
    assert response.headers["x-ratelimit-limit"] == "20"
    assert response.headers["x-ratelimit-remaining"] == "0"
    assert response.headers["x-ratelimit-backend"] == "redis"
    assert _HEX32.fullmatch(response.headers["x-request-id"])
    assert response.json() == {"detail": "请求过于频繁，请稍后再试"}
    assert fake.calls[0][2].startswith("ratelimit:v1:login:")
    assert _metric("rate_limit_hits_total", {"bucket": "login", "backend": "redis"}) == before + 1


def test_redis_exception_falls_back_to_memory(client, monkeypatch, enable_rate_limit):
    fake = _FakeRedis(error=RuntimeError("REDIS_DOWN"))
    monkeypatch.setattr(rate_limit, "get_redis", lambda: fake)
    monkeypatch.setattr(settings, "RATE_LIMIT_DEFAULT_PER_MIN", 1, raising=False)

    first = client.get("/api/v1/ping")
    assert first.status_code == 200
    assert first.headers["x-ratelimit-backend"] == "memory"
    assert first.headers["x-ratelimit-limit"] == "1"

    second = client.get("/api/v1/ping")
    assert second.status_code == 429
    assert second.headers["x-ratelimit-backend"] == "memory"
    assert int(second.headers["retry-after"]) >= 1
    assert fake.calls, "Redis 异常前应已尝试 Lua 调用"


def test_rate_limit_disabled_when_flag_missing(client, monkeypatch):
    # conftest 的 SimpleNamespace 不含 RATE_LIMIT_ENABLED，getattr 缺省 False
    monkeypatch.delattr(settings, "RATE_LIMIT_ENABLED", raising=False)
    for _ in range(3):
        response = client.get("/api/v1/ping")
        assert response.status_code == 200
        assert "x-ratelimit-limit" not in response.headers


# ---------------------------------------------------------------- 5. BGE 向量 L2 Redis 缓存


class _FakeVectorRedis:
    def __init__(self, data=None, *, fail_get=False, fail_set=False):
        self.data = dict(data or {})
        self.fail_get = fail_get
        self.fail_set = fail_set
        self.gets: list[str] = []
        self.sets: list[tuple[str, str, int | None]] = []

    def get(self, key):
        self.gets.append(key)
        if self.fail_get:
            raise ConnectionError("REDIS_DOWN")
        return self.data.get(key)

    def set(self, key, value, ex=None):
        if self.fail_set:
            raise ConnectionError("REDIS_DOWN")
        self.sets.append((key, value, ex))
        self.data[key] = value
        return True


@pytest.fixture
def recall_env(monkeypatch):
    monkeypatch.setattr(recall_service, "_LAST_EMBED_MODEL", recall_service._DEFAULT_EMBED_MODEL)
    monkeypatch.setattr(recall_service.settings, "EMBED_CACHE_TTL_SECONDS", 3600, raising=False)
    monkeypatch.setattr(recall_service.settings, "EMBED_WORKER_URL", "http://127.0.0.1:8799", raising=False)
    return monkeypatch


def _text_hash(scope: str, text: str) -> str:
    return hashlib.sha256(f"{scope}:{text}".encode("utf-8")).hexdigest()


def test_bge_vector_l2_redis_hit_skips_worker(recall_env):
    text = "Python 后端工程师"
    model = recall_service._DEFAULT_EMBED_MODEL
    key = recall_service._embed_l2_key(model, _text_hash("d", text))
    cache = _FakeVectorRedis({key: json.dumps([0.25, 0.75])})
    recall_env.setattr(recall_service, "get_redis", lambda: cache)
    post = Mock(side_effect=AssertionError("L2 命中时不得调用 /embed worker"))
    recall_env.setattr(recall_service, "httpx", SimpleNamespace(post=post))
    before = _metric("embed_cache_ops_total", {"tier": "l2_redis", "result": "hit"})

    vectors, used_model = recall_service._embed_texts(
        "http://worker.invalid", [text], is_query=False
    )

    assert vectors == [[0.25, 0.75]]
    assert used_model == model
    assert post.call_count == 0
    assert cache.gets == [key]
    # 回填 L1：再次编码同一文本不再访问 Redis / worker
    recall_env.setattr(recall_service, "get_redis", lambda: None)
    vectors2, _ = recall_service._embed_texts("http://worker.invalid", [text], is_query=False)
    assert vectors2 == [[0.25, 0.75]]
    assert _metric("embed_cache_ops_total", {"tier": "l2_redis", "result": "hit"}) == before + 1


def test_bge_vector_l2_miss_calls_worker_and_writes_back(recall_env):
    text = "岗位：FastAPI 微服务"
    model = "BAAI/bge-small-zh-v1.5"
    cache = _FakeVectorRedis()
    recall_env.setattr(recall_service, "get_redis", lambda: cache)

    def fake_post(url, json=None, timeout=None):
        return SimpleNamespace(
            raise_for_status=lambda: None,
            json=lambda: {"model": model, "vectors": [[1.0, 0.0]]},
        )

    recall_env.setattr(recall_service, "httpx", SimpleNamespace(post=fake_post))
    before = _metric("embed_cache_ops_total", {"tier": "l2_redis", "result": "miss"})

    vectors, used_model = recall_service._embed_texts(
        "http://worker.invalid", [text], is_query=True
    )

    assert vectors == [[1.0, 0.0]]
    assert used_model == model
    expected_key = recall_service._embed_l2_key(model, _text_hash("q", text))
    assert cache.sets and cache.sets[0][0] == expected_key
    assert cache.sets[0][2] == 3600  # TTL 来自 EMBED_CACHE_TTL_SECONDS
    assert json.loads(cache.sets[0][1]) == [1.0, 0.0]
    assert cache.data[expected_key] == '[1.0,0.0]'
    assert _metric("embed_cache_ops_total", {"tier": "l2_redis", "result": "miss"}) == before + 1


def test_bge_vector_redis_exception_degrades_silently(recall_env):
    text = "Redis 异常降级文本"
    cache = _FakeVectorRedis(fail_get=True, fail_set=True)
    recall_env.setattr(recall_service, "get_redis", lambda: cache)

    def fake_post(url, json=None, timeout=None):
        return SimpleNamespace(
            raise_for_status=lambda: None,
            json=lambda: {"model": recall_service._DEFAULT_EMBED_MODEL, "vectors": [[0.5, 0.5]]},
        )

    recall_env.setattr(recall_service, "httpx", SimpleNamespace(post=fake_post))

    vectors, used_model = recall_service._embed_texts(
        "http://worker.invalid", [text], is_query=False
    )
    assert vectors == [[0.5, 0.5]]
    assert used_model == recall_service._DEFAULT_EMBED_MODEL
    assert cache.gets, "应尝试读取 L2"

    # Redis 与 worker 同时不可用：静默返回 (None, None)，由上层降级词面检索
    recall_service._EMBED_CACHE.clear()
    recall_env.setattr(
        recall_service,
        "httpx",
        SimpleNamespace(post=Mock(side_effect=RuntimeError("WORKER_DOWN"))),
    )
    assert recall_service._embed_texts("http://worker.invalid", [text + "2"], is_query=False) == (
        None,
        None,
    )


# ---------------------------------------------------------------- 6. LLM 指标埋点


def _llm_ok(content: str):
    return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content))])


@pytest.fixture
def llm_module(monkeypatch):
    for name, value in dict(
        LLM_API_KEY="OFFLINE_TEST_KEY",
        LLM_BASE_URL="https://primary.invalid/v1",
        LLM_MODEL="metric-primary",
        LLM_FALLBACK_MODEL="metric-fallback",
        LLM_FALLBACK_BASE_URL="https://fallback.invalid/v1",
        LLM_TIMEOUT_SECONDS=60.0,
    ).items():
        monkeypatch.setattr(settings, name, value, raising=False)
    spec = importlib.util.spec_from_file_location(
        "metrics_llm_transport",
        Path(__file__).resolve().parents[1] / "app/services/llm.py",
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    clients = {
        "https://primary.invalid/v1": Mock(),
        "https://fallback.invalid/v1": Mock(),
    }
    factory = Mock(side_effect=lambda **kwargs: clients[kwargs["base_url"]])
    module.OpenAI = factory
    return module, clients


def test_llm_success_increments_prometheus_metrics(llm_module):
    module, clients = llm_module
    clients["https://primary.invalid/v1"].chat.completions.create.return_value = _llm_ok("OK")
    labels = {"model": "metric-primary", "status": "ok", "is_fallback": "false"}
    before = _metric("llm_requests_total", labels)
    hist_before = _metric("llm_request_duration_seconds_count", {"model": "metric-primary"})

    result = module.chat_with_model("S", "U")

    assert result.content == "OK" and result.model_used == "metric-primary"
    assert _metric("llm_requests_total", labels) == before + 1
    assert (
        _metric("llm_request_duration_seconds_count", {"model": "metric-primary"})
        == hist_before + 1
    )


def test_llm_fallback_records_error_and_success_metrics(llm_module):
    module, clients = llm_module
    clients["https://primary.invalid/v1"].chat.completions.create.side_effect = OpenAIError(
        "SYNTHETIC_FAILURE"
    )
    clients["https://fallback.invalid/v1"].chat.completions.create.return_value = _llm_ok(
        "FALLBACK_OK"
    )
    primary_err = {"model": "metric-primary", "status": "error", "is_fallback": "false"}
    fallback_ok = {"model": "metric-fallback", "status": "ok", "is_fallback": "true"}
    before_err = _metric("llm_requests_total", primary_err)
    before_ok = _metric("llm_requests_total", fallback_ok)

    result = module.chat_with_model("S", "U")

    assert result.content == "FALLBACK_OK" and result.model_used == "metric-fallback"
    assert _metric("llm_requests_total", primary_err) == before_err + 1
    assert _metric("llm_requests_total", fallback_ok) == before_ok + 1


def test_llm_timeout_and_total_failure_record_metrics(llm_module):
    module, clients = llm_module
    clients["https://primary.invalid/v1"].chat.completions.create.side_effect = APITimeoutError(
        request=object()
    )
    clients["https://fallback.invalid/v1"].chat.completions.create.side_effect = OpenAIError(
        "SYNTHETIC_FAILURE"
    )
    timeout_labels = {"model": "metric-primary", "status": "timeout", "is_fallback": "false"}
    fallback_err = {"model": "metric-fallback", "status": "error", "is_fallback": "true"}
    before_timeout = _metric("llm_requests_total", timeout_labels)
    before_err = _metric("llm_requests_total", fallback_err)

    with pytest.raises(HTTPException) as failure:
        module.chat_with_model("S", "U")

    assert failure.value.status_code == 502
    assert _metric("llm_requests_total", timeout_labels) == before_timeout + 1
    assert _metric("llm_requests_total", fallback_err) == before_err + 1
