#python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
"""FastAPI 应用入口"""
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.docs import (
    get_swagger_ui_html,
    get_swagger_ui_oauth2_redirect_html,
)
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from app.api.v1.router import api_router
from app.core.config import settings
from app.core.database import verify_db_ready
from app.core.observability import (
    METRICS_CONTENT_TYPE,
    ObservabilityMiddleware,
    render_metrics,
)
from app.core.rate_limit import RateLimitMiddleware
from app.core.redis_client import close_redis, ping_redis
from app.crud.user import ensure_admin_user

try:  # 兼容隔离测试对 app.core.database 的替身（可能未提供 SessionLocal）
    from app.core.database import SessionLocal
except ImportError:  # pragma: no cover - 仅测试替身环境触发
    SessionLocal = None

API_PREFIX = getattr(settings, "API_V1_STR", "/api/v1") or "/api/v1"

# Swagger UI 静态资源改为本地提供，避免运行时依赖 cdn.jsdelivr.net（国内访问不稳定会导致 /docs 白屏）
STATIC_DIR = Path(__file__).resolve().parent / "static"


def seed_admin() -> None:
    """幂等创建初始管理员（账号密码取自 .env，已存在则跳过）"""
    if SessionLocal is None:
        return
    db = SessionLocal()
    try:
        ensure_admin_user(db)
    finally:
        db.close()


async def startup() -> None:
    """应用启动初始化：只读检查数据库迁移版本 + 幂等初始化管理员。"""
    verify_db_ready()
    seed_admin()


async def shutdown() -> None:
    """应用关闭清理：释放 Redis 连接池。"""
    close_redis()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """应用生命周期：启动时只读检查数据库迁移版本 + 初始化管理员；关闭时释放 Redis 连接池。"""
    await startup()
    try:
        yield
    finally:
        await shutdown()


app = FastAPI(
    title=getattr(settings, "PROJECT_NAME", "毕设后端"),
    description="毕设后端服务",
    version="0.1.0",
    openapi_url=f"{API_PREFIX}/openapi.json",
    lifespan=lifespan,
    # 禁用默认 Swagger/ReDoc（其 JS/CSS 依赖 CDN，国内易白屏），改用下方本地资源版本
    docs_url=None,
    redoc_url=None,
)

# 中间件顺序（Starlette add_middleware 后注册的在最外层）：
# CORSMiddleware（最外层）→ ObservabilityMiddleware → RateLimitMiddleware（最内层）
# 先注册最内层，再依次向外包裹；保证 429 响应同样携带 X-Request-ID、安全响应头与访问日志。
app.add_middleware(RateLimitMiddleware)
app.add_middleware(ObservabilityMiddleware)

# CORS：允许前端跨域访问（仅放行配置中的白名单来源）
# CORS：它是后端设的"门禁名单"，告诉浏览器"这几个网站可以来调我接口"。没有它，前端就调不到后端。
app.add_middleware(
    CORSMiddleware,
    allow_origins=getattr(settings, "BACKEND_CORS_ORIGINS", []),#允许哪些"来源"来串门（白名单，去配置里读）
    allow_credentials=True,
    allow_methods=["*"],#允许用什么方法（`*` =全部，GET/POST/PATCH 都行）
    allow_headers=["*"],#允许带什么东西
)

# 挂载本地静态资源目录（本地 Swagger UI 的 css/js/favicon）
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/docs", include_in_schema=False)
async def local_swagger_ui():
    """自定义 Swagger UI：改用本地 css/js，规避 CDN 白屏"""
    return get_swagger_ui_html(
        openapi_url=app.openapi_url,
        title=f"{getattr(settings, 'PROJECT_NAME', '毕设后端')} - Swagger UI",
        oauth2_redirect_url="/docs/oauth2-redirect",
        swagger_js_url="/static/swagger-ui/swagger-ui-bundle.js",
        swagger_css_url="/static/swagger-ui/swagger-ui.css",
        swagger_favicon_url="/static/swagger-ui/favicon-32x32.png",
    )


@app.get("/docs/oauth2-redirect", include_in_schema=False)
async def local_swagger_ui_oauth2_redirect():
    """Swagger Authorize 登录时回调用的页面"""
    return get_swagger_ui_oauth2_redirect_html()


def _check_mysql() -> dict:
    """探活 MySQL：执行 SELECT 1 并返回状态与耗时，任何异常都不外抛。"""
    if SessionLocal is None:
        return {"status": "error", "detail": "database session unavailable"}
    started = time.perf_counter()
    db = None
    try:
        db = SessionLocal()
        db.execute(text("SELECT 1"))
    except Exception as exc:  # noqa: BLE001
        return {"status": "error", "detail": type(exc).__name__}
    finally:
        if db is not None:
            try:
                db.close()
            except Exception:  # noqa: BLE001
                pass
    latency_ms = round((time.perf_counter() - started) * 1000.0, 3)
    return {"status": "ok", "latency_ms": latency_ms}


@app.get("/healthz", include_in_schema=False)
def healthz():
    """/healthz 运维探活：MySQL 必须正常（否则 503）；Redis 允许降级（error 时 200 + degraded）。"""
    checks = {"mysql": _check_mysql(), "redis": ping_redis()}
    mysql_ok = checks["mysql"].get("status") == "ok"
    redis_degraded = checks["redis"].get("status") == "error"
    status = "ok" if mysql_ok and not redis_degraded else "degraded"
    return JSONResponse(
        status_code=200 if mysql_ok else 503,
        content={"status": status, "checks": checks},
    )


@app.get("/metrics", include_in_schema=False)
def metrics():
    """Prometheus 指标导出（仅容器内网抓取，不经前端 Nginx 暴露）。"""
    return Response(content=render_metrics(), media_type=METRICS_CONTENT_TYPE)


# 注册 v1 路由
app.include_router(api_router, prefix=API_PREFIX)
#`prefix=settings.API_V1_STR` → 意思是所有接口的网址都带一个固定头，比如`/api/v1`。
# 这样前端调用时，就不用每次写完整路径了。

@app.get("/")
def root() -> dict:
    """根路径健康检查"""
    return {"message": "Welcome to Graduation Project Backend", "docs": "/docs"}
