#!/usr/bin/env sh
set -eu

DB_HOST="${DB_HOST:-mysql}"
DB_PORT="${DB_PORT:-3306}"

echo "[entrypoint] 等待 MySQL ${DB_HOST}:${DB_PORT} TCP 就绪（最多 60 秒）..."

python - "$DB_HOST" "$DB_PORT" <<'PY'
import socket
import sys
import time

host = sys.argv[1]
port = int(sys.argv[2])
deadline = time.monotonic() + 60
last_error = None

while time.monotonic() < deadline:
    try:
        with socket.create_connection((host, port), timeout=1):
            print(f"[entrypoint] MySQL {host}:{port} 已就绪", flush=True)
            sys.exit(0)
    except OSError as exc:
        last_error = exc
        time.sleep(1)

print(
    f"[entrypoint] 错误：等待 MySQL {host}:{port} 超过 60 秒仍未就绪：{last_error}",
    file=sys.stderr,
    flush=True,
)
sys.exit(1)
PY

echo "[entrypoint] 执行数据库迁移：alembic upgrade head"
python -m alembic upgrade head

seed_flag="$(printf '%s' "${SEED_DEMO_DATA:-false}" | tr '[:upper:]' '[:lower:]')"
if [ "$seed_flag" = "true" ]; then
    echo "[entrypoint] SEED_DEMO_DATA=true，执行合成演示数据初始化..."
    python scripts/seed_demo_data.py
fi

echo "[entrypoint] 启动后端服务：uvicorn app.main:app --host 0.0.0.0 --port 8000"
exec uvicorn app.main:app --host 0.0.0.0 --port 8000
