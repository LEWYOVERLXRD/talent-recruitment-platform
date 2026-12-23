"""应用配置：通过 .env 读取环境变量，集中管理参数"""
from pathlib import Path
from urllib.parse import quote_plus

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# 项目根目录：backend/
BASE_DIR = Path(__file__).resolve().parent.parent.parent


class Settings(BaseSettings):
    # 基础信息
    PROJECT_NAME: str = "毕设后端"
    API_V1_STR: str = "/api/v1"

    # 数据库（拆分字段，便于处理密码中的特殊字符）
    DB_HOST: str = "localhost"
    DB_PORT: int = 3306
    DB_USER: str = "root"
    DB_PASSWORD: str = ""
    DB_NAME: str = "graduation_project"
    DB_ECHO: bool = False  # 是否打印 SQL 日志

    # 安全
    SECRET_KEY: str = Field(repr=False)
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24
    ALGORITHM: str = "HS256"

    # 初始管理员（服务启动时幂等创建，不开放注册）
    ADMIN_USERNAME: str = ""
    ADMIN_PASSWORD: str = ""
    ADMIN_REAL_NAME: str = "平台管理员"

    # 忘记密码（密保）安全策略
    RESET_MAX_FAILED: int = 5          # 连续答错多少次触发锁定
    RESET_LOCK_MINUTES: int = 15       # 锁定时长（分钟）

    # 跨域
    BACKEND_CORS_ORIGINS: list[str] = [
        "http://localhost:5173",
        "http://localhost:3000",
    ]

    # LLM 接入（后续阶段填充）
    LLM_API_KEY: str = ""
    LLM_BASE_URL: str = ""
    LLM_MODEL: str = "gpt-3.5-turbo"
    LLM_TIMEOUT_SECONDS: float = 60.0
    # 备用模型：主模型不可用时自动降级；留空则只使用主模型
    LLM_FALLBACK_MODEL: str = ""
    LLM_FALLBACK_BASE_URL: str = ""  # 留空则复用 LLM_BASE_URL

    # 技能抽取：本机推理 worker（可选实验接入；默认 llm 保持既有路线不变）
    # - SKILL_EXTRACT_BACKEND：llm（默认，原路线）| local_worker（本机 rbt3+LoRA worker）
    # - 配置为 local_worker 时：worker 不可用/响应非法/证据校验失败一律 502，禁止静默回退 LLM
    SKILL_EXTRACT_BACKEND: str = "llm"
    SKILL_WORKER_URL: str = ""  # 例：http://127.0.0.1:8766（仅回环）
    SKILL_WORKER_TIMEOUT_SECONDS: float = 120.0

    # 混合语义召回：本机 BGE 向量 worker（可选实验接入）
    # - EMBED_WORKER_URL 留空时，服务层自动复用 SKILL_WORKER_URL
    # - worker 不可用/未配置时自动降级为纯 Python 词面 TF-IDF 检索，不阻塞召回
    EMBED_WORKER_URL: str = ""  # 例：http://127.0.0.1:8766（仅回环）
    EMBED_WORKER_TIMEOUT_SECONDS: float = 15.0

    # 私有简历目录，不挂载到静态资源
    RESUME_STORAGE_DIR: Path = BASE_DIR / "private_uploads" / "resumes"

    # Redis（滑动窗口限流 + BGE 向量 L2 共享缓存）；留空则自动降级内存/关闭 L2
    REDIS_URL: str = ""
    REDIS_SOCKET_TIMEOUT_SECONDS: float = 1.5

    # 滑动窗口限流（按路径分桶，每分钟上限）
    RATE_LIMIT_ENABLED: bool = True
    RATE_LIMIT_LOGIN_PER_MIN: int = 20
    RATE_LIMIT_AI_PER_MIN: int = 15
    RATE_LIMIT_DEFAULT_PER_MIN: int = 180

    # 反向代理客户端 IP 解析（防直连端口伪造 X-Real-IP / X-Forwarded-For 绕过限流）
    # - TRUST_PROXY_HEADERS=false 时完全忽略转发头，始终使用直连对端地址；
    # - 默认仅当直连对端为回环/私有网段（如 Docker 内网 Nginx）或显式列入
    #   TRUSTED_PROXY_IPS（逗号分隔的 IP / CIDR）时才采信转发头。
    TRUST_PROXY_HEADERS: bool = True
    TRUSTED_PROXY_IPS: str = ""

    # BGE 向量 L2 Redis 缓存 TTL（秒）与结构化 JSON 访问日志开关
    EMBED_CACHE_TTL_SECONDS: int = 86400
    STRUCTURED_LOG_ENABLED: bool = True

    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        hide_input_in_errors=True,
    )

    @field_validator("SECRET_KEY")
    @classmethod
    def validate_signing_key(cls, value: str) -> str:
        if (len(value) < 32 or value != value.strip() or
                value.lower().startswith(("your_", "change-me", "replace-me"))):
            raise ValueError("SECRET_KEY 必须为至少 32 字符的独立随机密钥，不能使用默认值或占位符")
        return value

    def get_database_url(self) -> str:
        """构造 MySQL 连接字符串。

        使用 quote_plus 对密码做 URL 编码，避免密码里出现 + / @ : 等
        特殊字符导致 SQLAlchemy 解析 URL 时出错。
        """
        pwd = quote_plus(self.DB_PASSWORD)
        return (
            f"mysql+pymysql://{self.DB_USER}:{pwd}@"
            f"{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}?charset=utf8mb4"
        )


settings = Settings()
