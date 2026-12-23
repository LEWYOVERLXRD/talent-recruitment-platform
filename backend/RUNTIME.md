# Python 3.11 运行环境

本项目的已验收环境为 Windows x64、CPython 3.11.16。`requirements.txt` 固定直接依赖，`requirements-py311.lock.txt` 固定完整依赖并提供安装包哈希。

## 安装独立解释器和环境

在 PowerShell 中执行。目录可自行选择，以下示例在仓库根目录下创建 `.local/` 存放独立解释器与虚拟环境，所有 Python 命令使用完整解释器路径。

```powershell
$repoRoot = (Resolve-Path (Join-Path (Get-Location) '..')).Path  # 当前位于 backend 目录
$uv = Join-Path $env:USERPROFILE '.local\bin\uv.exe'  # 按本机 uv 安装位置调整
$install = Join-Path $repoRoot '.local\thesis-py311'
$venv = Join-Path $repoRoot '.local\thesis-py311-venv'
$env:UV_CACHE_DIR = Join-Path $repoRoot '.local\uv-cache-p0-1'

& $uv python install 3.11.16 --install-dir $install --no-bin --no-registry
& $uv venv --python (Join-Path $install 'cpython-3.11.16-windows-x86_64-none\python.exe') --no-python-downloads $venv
$python = Join-Path $venv 'Scripts\python.exe'
& $python -c 'import sys; print(sys.executable); print(sys.version)'
```

进入本文件所在的 `backend` 目录安装完整锁定依赖。

```powershell
& $uv pip sync --python $python --require-hashes --only-binary ':all:' --default-index https://pypi.org/simple requirements-py311.lock.txt
& $uv pip check --python $python
```

此锁文件经过两个独立 Python 3.11 环境验证，包含本地 OCR 所需的 ONNX Runtime 和图像处理组件。系统默认 Python 可继续用于其他项目。

## 配置签名密钥

`.env` 由本地保管，`.env.example` 提供字段占位符。配置加载要求签名密钥至少 32 字符，并拒绝旧默认值、示例占位符和首尾空白。实际密钥应使用随机生成值。

新环境先复制示例，保留已存在的配置文件。

```powershell
if (-not (Test-Path -LiteralPath '.env')) { Copy-Item -LiteralPath '.env.example' -Destination '.env' }
```

需要生成或轮换本地签名密钥时执行下面的命令。它只更新 `SECRET_KEY`，终端显示完成状态。

```powershell
& $python -c "import secrets; from dotenv import set_key; set_key('.env', 'SECRET_KEY', secrets.token_urlsafe(48)); print('Signing key updated')"
& $python -c "from app.core.config import settings; print('Configuration valid')"
```

继续在本地填写数据库和模型服务配置。密钥轮换会使此前签发的 JWT 失效，用户需要重新登录。测试使用独立临时密钥。

## 验证

```powershell
$tmp = Join-Path $repoRoot '.local\pytest-tmp'
& $python -m pytest tests -q --basetemp $tmp -o "cache_dir=$repoRoot/.local/thesis-pytest-cache"
```

全量回归包含实际 OCR 测试，会在临时目录生成没有文本层的合成扫描 PDF，调用项目的 RapidOCR 实现识别中英文，并阻止该用例访问网络。

P0-1 启动验收使用真实 FastAPI 生命周期和 Uvicorn，数据库限定为内存 SQLite，MySQL 连接和 LLM 客户端均被测试边界阻止。完整 MySQL 启动与业务验收安排在数据库迁移阶段。

## 空库与存量库 Alembic 迁移及启动顺序

MySQL 业务表由 Alembic 迁移脚本管理与创建；应用启动时只读校验数据库迁移状态（未登记或版本与项目 head 不一致时拒绝启动，不自动建表），通过校验后再按配置幂等初始化管理员。

### 场景 A：全新空库初始化
1. 在 MySQL 8.0.46 中创建空库，并确保 `backend/.env` 中的 `DB_NAME` 与实际创建的库名完全一致。
2. 进入 `backend` 目录执行迁移与版本核验：

```powershell
& $python -m alembic upgrade head
& $python -m alembic current
```

3. 预期 `alembic current` 输出 `0002 (head)`，目标库共生成 **21 张业务表**（含 `alembic_version` 共 22 张表）。

### 场景 B：未登记存量库升级
1. 仅适用于**已核对物理结构与 `0001` 基线完全一致**的未登记存量库。
2. **先执行全量数据库备份**，再依次登记基线版本并升级至 `0002`：

```powershell
& $python -m alembic stamp 0001
& $python -m alembic upgrade head
& $python -m alembic current
```

### 启动顺序
迁移校验通过后，依次启动后端与前端：

```powershell
# 1) 后端（backend 目录）
& $python -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# 2) 前端（frontend 目录，Node.js 24）
npm ci
npm run dev
```

## AI 演示配置

`backend/.env` 中的模型相关变量用于技能抽取、人岗匹配和企业端面试题生成：

| 变量 | 说明 | 本地测试服务示例 |
| --- | --- | --- |
| `LLM_API_KEY` | 模型服务密钥（兼容 OpenAI 接口） | `mock-key-for-demo` |
| `LLM_BASE_URL` | 兼容 OpenAI 的服务地址 | `http://127.0.0.1:18888/v1` |
| `LLM_MODEL` | 主模型名称 | `mock-primary-qwen` |
| `LLM_FALLBACK_MODEL` | 备选回退模型名称（可选） | `mock-fallback-qwen` |

离线演示或答辩前复测可直接从仓库根目录运行 `.\tools\demo\start_mock_openai.ps1`（自动探测虚拟环境或通过 `-PythonExe` 指定解释器）启动本地 OpenAI 兼容测试服务，合成简历见 `tools/demo/synthetic_resume.txt`，无需调用付费外网模型；接入真实大模型时替换为实际接口地址与密钥即可。

## GitHub Actions CI 检查

仓库根目录 `.github/workflows/ci.yml` 配置了三项独立检查（仅授予 `contents: read` 权限，所有 Actions 依赖固定至完整提交 SHA）：

1. **后端回归（`backend-tests`）**：Ubuntu + Python 3.11，通过 `pip install --require-hashes -r backend/requirements-py311.lock.txt` 安装依赖后运行全量 `pytest tests -q --tb=short`（AI 调用使用 `conftest.py` 离线替身）。
2. **前端检查（`frontend-check`）**：Ubuntu + Node.js 24，在 `frontend` 依次执行 `npm ci`、`npm test` 与 `npm run build`。
3. **MySQL 迁移验证（`mysql-migration`）**：Ubuntu + `mysql:8.0.46` 服务容器，通过环境变量传入连接信息，执行 `python backend/scripts/validation/validate_mysql_p0_2.py --mode ci-container`（保留 `--mode local-backup` 供 Windows 本地备份恢复验收，可通过 `--workspace-dir` / `--p0-2-dir` / `--local-dir` 或环境变量 `VALIDATE_WORKSPACE_DIR` 指定数据目录，默认相对当前目录）。
