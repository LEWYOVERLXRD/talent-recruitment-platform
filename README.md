# 高端人才定制化智能招聘平台

面向猎头机构、企业招聘方与求职者的智能招聘协作平台。系统以 **FastAPI + Vue 3 + MySQL 8.0** 为基础，采用 **大小模型协同** 的三层 AI 架构：本地小模型负责高频、可解释的简历技能抽取与语义召回，云端大模型仅在低频精排与定制化面试题生成等按需场景调用，兼顾效果、成本与隐私。

## 核心特性

- **5 类业务角色与数据隔离**：代码中平台角色枚举 `UserRole` 为 4 类（平台管理员 `admin`、企业招聘方 `recruiter`、猎头 `headhunter`、求职者 `jobseeker`）；企业招聘方再按企业内角色 `CompanyRole` 分为企业主管（`manager`）与企业成员（`staff`），猎头在机构内按 `AgencyMember.role` 分为机构主管与普通成员。由此对应企业主管、企业成员、猎头顾问、求职者、平台管理员 5 类业务身份，菜单、接口与数据范围按角色与所属机构/企业隔离。
- **一站式岗位工作台**：合作指派、投递记录、推荐推进与 F 风格 4 列招聘看板合体，猎头与企业主管在同一岗位上下文中完成全流程协作。
- **大小模型协同**：本地 `hfl/rbt3 + LoRA` 技能抽取（附原文偏移证据）+ 本地 `BAAI/bge-small-zh-v1.5` 语义召回 + 云端 OpenAI 兼容 LLM 按需精排与面试题生成。
- **人工可核对的 AI 闭环**：技能抽取结果必须经人工确认/拒绝/补充后生效；AI 仅给出辅助依据，不做自动录用决策。
- **可逆状态管理**：误操作回退、重开推荐、删除草稿均保留审计事件，降低协作试错成本。
- **隐私优先**：AI 召回仅使用脱敏摘要；云端 LLM 调用前移除邮箱、手机号与座机等联系方式；大模型权重与真实业务数据不入库。

## 界面预览

### B 端一站式岗位工作台 & F 风格 4 列招聘看板

![B 端一站式岗位工作台与 4 列招聘看板](docs/screenshots/01_kanban_board.png)

### 候选人详情：左栏简历原文证据定位 + 右栏 LoRA 技能核对

![候选人详情：左栏简历原文证据定位与右栏 LoRA 技能核对](docs/screenshots/02_candidate_ai_skills.png)

### 求职端极简 D 风格：悬浮胶囊导航、职位广场与求职名片

![求职端极简 D 风格：悬浮胶囊导航、职位广场与求职名片](docs/screenshots/03_jobseeker_portal.png)

## 大小模型协同三层架构

```mermaid
flowchart LR
    subgraph Client["浏览器"]
        UI["Vue 3 + Vite + Element Plus<br/>Pinia · Vue Router · Axios"]
    end

    subgraph Edge["接入层"]
        NGINX["Nginx<br/>静态资源托管 + /api 反向代理"]
    end

    subgraph App["应用层"]
        API["FastAPI + SQLAlchemy 2.x + Pydantic v2<br/>JWT 鉴权 · 角色与数据范围校验"]
    end

    subgraph Data["数据层"]
        MYSQL[("MySQL 8.0<br/>utf8mb4 · 21 张业务表")]
        REDIS[("Redis 7<br/>限流 + BGE 向量缓存")]
    end

    subgraph Obs["可观测性（容器内网）"]
        PROM["Prometheus /metrics<br/>请求 / LLM / 限流 / 缓存指标"]
    end

    subgraph LocalAI["本地小模型 model_worker（可选，CPU 推理）"]
        RBT["hfl/rbt3 + LoRA (r=8, α=16)<br/>简历技能抽取 · 原文偏移证据"]
        BGE["BAAI/bge-small-zh-v1.5<br/>512 维语义向量"]
    end

    subgraph CloudAI["云端 LLM（OpenAI 兼容接口）"]
        LLM["深度人岗匹配分析<br/>定制化面试题生成"]
    end

    UI --> NGINX --> API
    API --> MYSQL
    API --> REDIS
    API -.->|"GET /metrics"| PROM
    API -->|"POST /infer"| RBT
    API -->|"POST /embed"| BGE
    API -->|"低频按需调用<br/>主备模型自动切换"| LLM
```

### 1. 简历技能抽取：`hfl/rbt3 + LoRA`

| 项目 | 实测参数 / 结果 |
| --- | --- |
| 基座模型 | `hfl/rbt3`，`38,476,800` 参数（含双任务头共 `38,482,952` 参数） |
| 微调方式 | 自训 `LoRA (r=8, α=16)` 适配器，仅 `79,880` 个可训练参数，占全量 `0.21%`（约 1/482） |
| 检查点体积 | `317.8 KB` |
| 挑战测试集端到端 F1 | `0.5556`（对比词典基线 `0.3333`、全量微调 `0.5111`） |
| CPU 加载耗时 | `~0.34s` |
| 输出形态 | 技能名 + 原文起止偏移量，前端高亮定位原文证据，人工核对后生效 |

### 2. AI 找人语义召回：`BAAI/bge-small-zh-v1.5`

| 项目 | 实测参数 / 结果 |
| --- | --- |
| 向量模型 | `BAAI/bge-small-zh-v1.5`，`23,953,920` 参数，`512` 维向量，最大 `512 tokens` |
| CPU 加载耗时 | `~0.18s` |
| 输入处理 | 岗位文本与候选人摘要均先脱敏，再向量化检索 |
| 三路融合打分 | `0.55 × 语义相似度 + 0.35 × 已核对技能 + 0.10 × 基础条件契合` |
| 优雅降级 | 本地模型不可用时自动降级为纯 Python 词面 TF-IDF 检索（中文 2-gram + 英文词项） |

### 3. 深度人岗匹配与定制化面试题：云端 LLM API

| 项目 | 说明 |
| --- | --- |
| 接入协议 | 兼容 OpenAI 的云端 LLM API，与具体供应商解耦，可通过 `.env` 切换任意模型 |
| 稳定性 | 支持主模型 / 备选模型自动切换与超时兜底 |
| 调用时机 | 低频按需调用：深度人岗匹配分析、结构化定制面试题生成等 |
| 数据边界 | 发送前移除常见邮箱、手机号、座机等联系方式，仅使用固定交付快照 |

> **实验局限说明**：上述技能抽取 F1 来源于小样本合成挑战集（`ml/lora_compare/artifacts/results.json`），用于验证小模型 LoRA 结构迁移与工程可复现性，不代表在真实全量简历上的泛化性能；匹配分数仅用于辅助排序，不构成准确率指标或录用依据。

### 4. 可复现 GPU 基准实验实测（Phase 2/3）

以下数字全部来自仓库内 `ml/benchmarks/` 可复现代码在 4 × NVIDIA H20-3e（CUDA）上以真实模型运行的 `smoke=false` 实测结果，原始 JSON/Markdown 位于 `ml/benchmarks/results/`，完整表格、95% Bootstrap 置信区间、Paired Bootstrap p-value、Pareto 前沿与一键复现命令见 [`ml/benchmarks/RESULTS.md`](ml/benchmarks/RESULTS.md)：

| 实验 | 设置 | 关键实测结果（真实模型，非 smoke） |
| --- | --- | --- |
| Exp 1 技能抽取 | 3 基座 × `full`/`lora`（r=4/8/16, qv；r=8, qkvo_ffn）× 5 seeds（75 runs，`resume_skill_v2` test 68 文档/166 提及） | 最优 e2e micro F1：`macbert-base/full` **0.9579 ± 0.0091**；最优轻量 LoRA：`macbert-base/lora(r=8, qkvo_ffn)` **0.9427 ± 0.0197**（可训练参数 **1.30%**，neg+plan 误报率 **0.0200**）；`rbt3/lora(r=8, qkvo_ffn)` **0.8003 ± 0.0014**（参数 **0.89%**，GPU P50 3.01 ms） |
| Exp 2 大小模型级联 | Exp1 最优 LoRA（macbert r8 qkvo_ffn, seed42）+ `Qwen/Qwen2.5-7B-Instruct` hf_local（0-shot & 3-shot；`batch_size=8` + left padding，另抽样 15 条测 `batch_size=1` 单请求延迟） | 0-shot：LLM-only **0.9683**，级联 `tau=0.90` **0.9956**（仅 45.6% 路由，平均延迟 **205.6 ms**，成本 **$0.2122/1k** vs 纯 LLM $0.4938/1k）；3-shot：LLM-only **0.9867**，级联 `tau=0.90` **0.9912**；批吞吐 **2.20 / 2.48 docs/s**，单请求 P50/P95 **1.16/2.88 s**（0-shot）、**1.11/2.32 s**（3-shot） |
| Exp 3 混合召回 + FAISS | `recall_bench_v2`（val 16 / test 24 岗位 × 240 候选人），BGE-small-zh-v1.5 + 231 组网格搜索 + 五路消融；FAISS 1k–100k × 512 维压测 | Test NDCG@10：TF-IDF 0.7976、技能结构化 **0.9660**、BGE 单向量 0.5213、等权融合 0.9551、验证集寻优融合 **0.9660**（invariant 最优权重 (0.00, 1.00, 0.00)）；100k 向量：numpy P50 0.515 ms，FAISS FlatIP 7.15 ms，HNSW（M=32, efC=200, efS=256）1.15 ms 且 Top-10 Recall@10 0.4330 |
| Exp 4 BGE 领域微调 | `BAAI/bge-small-zh-v1.5` LoRA（1080 组难负例三元组，与 Exp3 test 零重叠；3 epochs，可训练参数 0.27%） | 训练损失 2.156 → 1.523；单向量 NDCG@10 0.5213 → **0.5313**（Δ +0.0100, p=0.574，不显著）；三路融合 NDCG@10 0.9551 → 0.9554（Δ +0.0003, p=0.742，不显著）；轻量 adapter 259 KB |

> 说明：Exp 1 旧挑战集表（0.5556 等）与 Exp 3/4 新扩容基准使用不同数据集与口径，不可横向混用；新基准的模型选型、词表与冻结数据说明见 `ml/benchmarks/README.md`。所有 `--smoke` 模式仅用于本地 CPU 流程测试，不代表真实模型效果。

## 业务工作流与权限亮点

- **一站式岗位工作台**：岗位详情内整合合作指派、投递记录与推荐推进；企业端 4 列看板为「已推荐 / 面试中 / 已通过 / 不合适」，猎头端为「新投递 / 已推荐 / 面试中 / 已通过」，并支持看板与列表视图切换。
- **机构人才库权限隔离与转派交接**：机构主管统管本机构任务与档案，普通成员仅能访问本人负责范围；支持同机构内转派负责人并保留历史建档人，避免人员变动造成数据断档。
- **可逆状态管理**：支持投递状态回退、重开推荐、删除推荐/投递草稿等逆行操作，均受角色与状态机约束并记录审计事件。
- **隐私脱敏与人工证据核对闭环**：技能抽取附带原文偏移高亮；AI 语义召回只使用脱敏摘要；云端 LLM 仅在低频精排与面试题生成时按需调用；技能与匹配结果均需人工确认。
- **五类业务角色边界**：平台管理员（`UserRole.admin`）负责平台级管理；企业招聘方（`UserRole.recruiter`）按企业内 `CompanyRole`（`manager`/`staff`）区分企业主管与企业成员；猎头顾问（`UserRole.headhunter`）在承接授权范围内操作，机构内再由 `AgencyMember.role` 区分主管与普通成员；求职者（`UserRole.jobseeker`）维护求职名片、浏览职位并投递。

## 生产级可观测性与防护

- **全链路请求追踪 `X-Request-ID`**：优先采纳符合 `^[A-Za-z0-9._-]{1,64}$` 的入站请求头，否则自动生成 UUID；响应头回传，Nginx 反代透传，便于跨层排查。
- **结构化 JSON 访问日志**：每个请求输出单行 JSON（`ts`、`level`、`event=http_request`、`request_id`、`method`、`path`、`route` 模板、`status_code`、`latency_ms`、`client_ip`），路由模板化防高基数；严禁记录 Authorization、Cookie、密码、Token 或简历正文。
- **安全响应头**：统一补充 `X-Content-Type-Options: nosniff`、`X-Frame-Options: DENY`、`Referrer-Policy: strict-origin-when-cross-origin`。
- **运维探活 `/healthz`**：探活 MySQL（`SELECT 1` + 耗时）与 Redis；MySQL 正常时返回 `200`（Redis 异常时 `status=degraded` 仍为 `200`，允许降级），MySQL 失败返回 `503`。前端 Nginx 已开放 `location = /healthz` 供外部直接探活；Docker Compose 后端健康检查使用该端点。
- **Prometheus `/metrics`**：暴露 `http_requests_total`、`http_request_duration_seconds`、`llm_requests_total`、`llm_request_duration_seconds`、`rate_limit_hits_total`、`embed_cache_ops_total`（`llm.py` 每次模型尝试记录耗时与主备结果；`recall_service.py` 记录 L1/L2 缓存命中）；仅限容器内网 `backend:8000/metrics` 抓取，不经前端 Nginx 对公网暴露。
- **Redis Lua 滑动窗口限流**：单条 Lua 脚本原子执行 `ZREMRANGEBYSCORE → ZCARD → ZADD → PEXPIRE`；按路径分桶（`login` 登录/找回密码 20 次/分、`ai` 匹配分析/面试题/语义召回/技能抽取写请求 15 次/分、`default` 其余接口 180 次/分，均按客户端 IP，`ai` 桶额外按归一化端点维度）；正常响应附带 `X-RateLimit-Limit / Remaining / Backend`，超限返回 `429` + `Retry-After` 与中文提示。
- **可信代理客户端 IP 解析**：仅当直连对端为回环/私有网段（如 Docker 内网 Nginx）或显式列入 `TRUSTED_PROXY_IPS`（逗号分隔 IP/CIDR）时才采信 `X-Real-IP` / `X-Forwarded-For`，否则忽略转发头并使用直连对端地址，避免后端端口直连时伪造请求头绕过限流；`TRUST_PROXY_HEADERS=false` 可完全关闭转发头信任。
- **无 Redis 优雅降级**：`REDIS_URL` 留空、未安装 `redis` 或 Redis 调用异常时，限流自动回退到线程安全进程内内存滑动窗口（`X-RateLimit-Backend: memory`），绝不会因 Redis 故障导致接口 `500`。
- **BGE 两级向量缓存**：保留进程内 L1 LRU（`_EMBED_CACHE`），新增 Redis L2 共享缓存（key `embed:v1:{model}:{text_sha256}`，TTL 默认 `EMBED_CACHE_TTL_SECONDS=86400`）；L2 命中直接回填 L1、不再外发 `/embed` worker，Redis 异常静默降级不影响召回主链路。

## 快速开始（Docker Compose 一键部署）

支持 Windows、macOS（含 Apple Silicon）与 Linux，需安装 Docker Desktop 或 Docker Engine（含 Docker Compose v2）。

### 1. 准备环境变量文件

```bash
cp .env.example .env
```

Windows PowerShell：

```powershell
Copy-Item .env.example .env
```

### 2. 生成至少 32 位随机 `SECRET_KEY`

macOS / Linux：

```bash
openssl rand -hex 32
```

Windows PowerShell：

```powershell
$bytes = New-Object byte[] 32
[System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
($bytes | ForEach-Object { $_.ToString("x2") }) -join ""
```

也可使用 `([guid]::NewGuid().ToString("N") + [guid]::NewGuid().ToString("N"))` 生成 64 位十六进制随机串。将生成结果填入 `.env` 的 `SECRET_KEY`，并按需替换数据库口令、管理员口令与 LLM 配置；示例占位符会被启动校验拒绝。

### 3. 启动服务

```bash
docker compose up -d --build
```

首次构建会启动 MySQL 与 Redis，随后后端执行 Alembic 迁移、写入幂等合成演示数据并启动后端与前端（共 4 个容器：MySQL、Redis、后端、前端）。

#### 跨架构说明（`linux/amd64` / `linux/arm64`）

- 五个基础镜像（`mysql:8.0`、`redis:7-alpine`、`python:3.11-slim`、`node:20-alpine`、`nginx:1.27-alpine`）均原生提供 `linux/amd64` 与 `linux/arm64` 多架构清单；Apple Silicon 上的 Docker Desktop 会自动选择原生 `arm64` 镜像。
- 新增依赖 `redis`（5.2.1）与 `prometheus-client`（0.21.1）均提供纯 Python `py3-none-any.whl`，`amd64` / `arm64` 零编译、无需额外系统库。
- `backend/requirements.txt` 中的原生扩展依赖（`bcrypt`、`cryptography`、`PyMuPDF`、`opencv-python`、`onnxruntime`、`numpy` 等）均已提供 Linux `aarch64` + Python 3.11 的 `manylinux` 预编译 wheel；`rapidocr_onnxruntime` 为纯 Python 的 `py3-none-any` wheel（其推理后端由同样提供 `aarch64` wheel 的 `onnxruntime` 承担），因此两种架构均无需额外编译工具链。
- Dockerfile 中安装的 `libgl1`、`libglib2.0-0`、`libgomp1` 在 Debian `amd64` / `arm64` 仓库中均有对应包。若在 Apple Silicon 上需强制模拟 `amd64` 构建，可设置 `DOCKER_DEFAULT_PLATFORM=linux/amd64` 后再执行 `docker compose up -d --build`。

### 4. 访问平台

打开 <http://localhost:8080>。

### 演示账号

所有演示数据均为 100% 合成脱敏数据，由 `backend/scripts/seed_demo_data.py` 幂等写入（`SEED_DEMO_DATA=true` 时在容器启动阶段执行）：

| 角色 | 账号 | 密码 | 说明 |
| --- | --- | --- | --- |
| 企业主管 | `demo_recruiter` | `DemoPass2026!` | 演示企业「星河智聘科技有限公司」 |
| 猎头顾问 | `demo_hunter` | `DemoPass2026!` | 演示机构「启航猎聘」 |
| 求职者 | `demo_seeker` | `DemoPass2026!` | 已准备合成求职名片与投递数据 |
| 平台管理员 | `.env` 中的 `ADMIN_USERNAME` | `.env` 中的 `ADMIN_PASSWORD` | 启动时按配置幂等创建 |

### 本地源码启动要点

不使用容器时，可参考以下顺序（Python 3.11，依赖见 `backend/requirements-py311.lock.txt` 与 `backend/RUNTIME.md`）：

```bash
# 1) 准备 MySQL 8.0 空库（utf8mb4）
# 2) 配置 backend/.env（DB_*、SECRET_KEY、LLM_* 等）
cd backend
python -m alembic upgrade head
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# 3) 另开终端启动前端
cd frontend
npm ci
npm run dev
```

前端开发服务器默认访问 <http://127.0.0.1:5173>，并将 `/api` 代理到 `127.0.0.1:8000`。离线演示时可使用 `tools/demo/` 下的本地 OpenAI 兼容测试服务与合成简历，详见 `tools/demo/DEMO_PREP.md`。

### 可选：挂接宿主机 `model_worker/worker.py`

如需启用本地技能抽取与 BGE 语义召回，可在宿主机仓库根目录启动 worker（本机需具备基座模型与 `BAAI/bge-small-zh-v1.5` 的本地 HF 缓存；LoRA 适配器默认读取仓库内 `ml/artifacts/lora_rbt3/adapter.pt`，无需外部训练目录）：

```bash
python model_worker/worker.py --port 8766 --threads 4
```

`model_worker` 与可复现实验的权重关系：生产默认路径保持既有轻量兼容冻结权重 `hfl/rbt3 + LoRA(r=8, α=16)`（`ml/artifacts/lora_rbt3/adapter.pt`，317.8 KB），以兼容既有后端单测与离线部署；Phase 2/3 Exp1 扩容基准中综合最优的本地 LoRA 为 `hfl/chinese-macbert-base + LoRA(r=8, qkvo_ffn)`（e2e micro F1 0.9427，见 `ml/benchmarks/RESULTS.md`），如需切换可通过环境变量覆盖（适配器需为可加载的 PEFT 目录/文件，模型缓存需本地可用）：

```dotenv
MODEL_WORKER_BASE_MODEL=hfl/chinese-macbert-base
MODEL_WORKER_ADAPTER_PATH=/path/to/exp1_runs/checkpoints/hfl_chinese_macbert_base_lora_r8_qkvo_ffn_seed42
# 可选：MODEL_WORKER_EMBED_MODEL、MODEL_WORKER_ALLOW_ONLINE（默认离线 HF_HUB_OFFLINE=1）
```

随后在根目录 `.env` 中配置并重启后端容器：

```dotenv
SKILL_EXTRACT_BACKEND=local_worker
SKILL_WORKER_URL=http://host.docker.internal:8766
EMBED_WORKER_URL=http://host.docker.internal:8766
```

未挂接 worker 时，技能抽取走云端 LLM 默认路线，AI 召回自动降级为纯 Python 词面 TF-IDF 检索，不影响核心业务流程。

### 为什么大模型权重与真实业务数据不进 Git 仓库

- **体积与许可**：`hfl/rbt3`、`bge-small-zh-v1.5` 等权重体积远超代码仓库合理范围，并受各自模型许可约束。
- **隐私与合规**：真实简历、联系方式、上传附件属于敏感个人信息，不应进入版本历史。
- **安全**：`.env` 中的密钥、口令与 API Key 一律不入库；仓库仅保留 `.env.example` 占位模板。
- **隔离**：`.gitignore` 已覆盖 `.env*`、`private_uploads/`、`runtime/`、`.local/`、`*.pt`、`*.pth`、`*.onnx`、`*.safetensors`、`*.bin` 等运行期与模型文件。

## 工程质量与测试覆盖

- **后端自动化测试**：`pytest` **450 passed / 1 skipped**（1 skipped 为未安装 faiss 的可选向量索引用例；`0 failed`、`0 warnings`），覆盖权限边界、跨企业数据隔离、状态机回退、简历解析与技能抽取、混合召回融合与降级、人岗匹配发云端前脱敏、LLM 主备兜底、面试题快照、`X-Request-ID`、`/healthz`、`/metrics`、滑动窗口限流、可信代理 IP 防伪造、BGE L2 缓存降级与可选向量索引适配层等。
- **前端单元测试与构建**：`node --test` **23 passed**（原 13 + 新增权限矩阵/表单校验/并发竞态 10 条）；`npm run build` 成功，Element Plus 按需自动引入后 JS 合计 gzip 从 520.57 kB 降至 368.66 kB（-29.2%）。
- **ML 基准与 worker 测试**：`pytest ml/ model_worker/tests` **180 passed / 3 skipped**（3 skipped 为本地无 torch/transformers 时的重型模型测试，CPU `--smoke` 全覆盖），覆盖 Exp1~Exp4 防泄露/确定性/指标/端到端 smoke、打包器安全、worker 可移植性与分段推理。
- **数据库迁移**：Alembic 规范化迁移共 **2** 个版本（`0001_baseline_20_tables`、`0002_interview_question_sets`），新建 **21 张业务表**（含 `alembic_version` 共 22 张表）。
- **持续集成**：GitHub Actions 执行后端全量 pytest、前端测试与构建、MySQL 8.0 迁移与启动校验。

```bash
# 后端测试
cd backend
pytest tests -q

# 前端测试
cd frontend
npm test
```

## 仓库目录结构

```text
.
├── backend/
│   ├── alembic/                 # Alembic 迁移配置与 versions（2 个版本）
│   ├── app/
│   │   ├── api/v1/endpoints/    # 接口层：路由与参数校验
│   │   ├── services/            # 业务层：权限、状态机、AI 与流程编排
│   │   ├── crud/                # 数据访问层
│   │   ├── models/              # SQLAlchemy ORM 模型
│   │   ├── schemas/             # Pydantic 请求/响应结构
│   │   ├── core/                # 配置、数据库会话、安全工具
│   │   └── static/              # Swagger UI 静态资源
│   ├── scripts/                 # 演示数据与数据库校验脚本
│   ├── tests/                   # pytest 测试套件（450 passed，含安全/脱敏/代理/向量索引测试）
│   ├── Dockerfile
│   └── requirements*.txt
├── frontend/
│   ├── src/
│   │   ├── api/                 # 请求封装
│   │   ├── views/               # 按角色与模块划分的页面
│   │   ├── layouts/             # 统一外壳与导航
│   │   ├── router/ · stores/    # 路由守卫与状态管理
│   │   └── style.css
│   ├── tests/                   # node --test 单元测试（23 个用例）
│   ├── Dockerfile / nginx.conf
│   └── package.json
├── ml/
│   ├── data/ evaluation/ experiments/ lora_compare/   # 算法资产（词表/冻结数据/评测/训练/挑战集）
│   ├── artifacts/lora_rbt3/     # 轻量 LoRA 适配器（317.8 KB，配 SHA256SUMS.txt）
│   └── benchmarks/              # B 档四大可复现 GPU 实验（exp1~exp4 + 打包/多卡调度 + RESULTS.md + results/）
├── model_worker/
│   └── worker.py                # 本地 rbt3+LoRA / BGE 推理服务（可选，支持环境变量切换模型/适配器）
├── docs/adr/                    # 架构决策记录（ADR 001~005）
├── tools/
│   ├── demo/                    # 离线演示与本地 OpenAI 兼容测试服务
│   └── eval_hybrid_recall.py    # 混合语义召回离线消融评测
├── docs/
│   ├── screenshots/             # README 界面截图
│   └── superpowers/specs/       # 设计规格文档
├── .github/workflows/ci.yml     # CI：后端测试 / 前端测试构建 / MySQL 迁移校验 / ML 与 Worker 测试
├── .env.example                 # 环境变量占位模板
├── docker-compose.yml           # MySQL + Redis + 后端 + 前端一键编排
├── .gitignore
└── README.md
```
