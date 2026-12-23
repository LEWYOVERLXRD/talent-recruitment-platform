# 架构决策记录（ADR）索引

本目录记录本仓库在权限隔离、混合语义召回、并发一致性、AI 安全与演化架构方面的关键设计决策。每篇 ADR 都基于仓库真实源码中的文件路径与符号名编写，明确区分：

- **已落地（Accepted）**：代码中已经存在并有自动化测试覆盖的实现；
- **提案（Proposed）**：尚未进入主链路的演进方案、评估计划或待补齐项；
- **备选方案（Alternatives）**：被评估但未采用的路线及其代价。

## ADR 列表

| 编号 | 标题 | 状态 | 核心决策 | 主要代码入口 |
| --- | --- | --- | --- | --- |
| [001](001-permission-first-hybrid-recall.md) | 权限前置的混合语义召回 | Accepted（权限前置与三路融合）；Proposed（验证集网格权重定标） | 先用 SQL 权限条件限定候选人池，再做 BGE 语义、已核对技能、基础条件三路融合打分；BGE 不可用时自动降级为词面 TF-IDF | `backend/app/services/recall_service.py`、`backend/app/services/candidate_access.py`、`backend/app/services/job_access.py`、`tools/eval_hybrid_recall.py` |
| [002](002-concurrency-optimistic-lock-and-savepoint.md) | 乐观锁、行级锁与保存点 | Accepted | 以 `version`/`round_no`/`skill_revision` 做乐观并发控制，写路径按固定顺序 `SELECT ... FOR UPDATE`，`Skill` 词条并发创建使用 `begin_nested()` 保存点；`match_service.run_match` 在 LLM 调用期间释放数据库事务，返回后重新加锁并二次校验 | `backend/app/services/job_locks.py`、`backend/app/services/match_service.py`、`backend/app/services/skill_service.py`、`backend/app/services/match_inputs.py` |
| [003](003-ai-safety-degradation-and-evidence-grounding.md) | AI 安全、证据约束与降级原则 | Accepted（现有防线与降级语义）；Proposed（匹配提示词脱敏补齐） | 提示词注入防御、Pydantic 二次校验、联系方式脱敏、逐字原文证据校验、人工核对闭环；本地 LoRA 抽取 fail-closed、BGE 召回 fail-soft 到 TF-IDF、云端 LLM 主备切换 | `backend/app/services/skill_service.py`、`backend/app/services/interview_question_service.py`、`backend/app/services/match_service.py`、`backend/app/services/llm.py`、`model_worker/worker.py` |
| [004](004-ann-retrieval-scaling-and-faiss.md) | 向量召回扩容与 FAISS 演进 | Proposed（FAISS 与多租户过滤演进）；Accepted（当前全量 Python 余弦基线） | 量化全量加载与 Python 余弦扫描的 O(N) 瓶颈；规划 FlatIP/HNSW 与 Pre-filter/Post-filter + IDSelector 的权限过滤权衡，默认路径保持不变 | `backend/app/services/recall_service.py`、`tools/eval_hybrid_recall.py`；规划中的 `ml/benchmarks/exp3_hybrid_recall_faiss/` |
| [005](005-dual-model-cascade-architecture.md) | 大小模型协同与置信度路由级联 | Accepted（本地 LoRA / BGE / 云端 LLM 分工）；Proposed（置信度路由级联） | 高频技能抽取与召回由本地小模型承担，低频深度匹配与面试题由云端 LLM 承担；规划小模型置信度阈值路由到 LLM 的级联、Pareto 评估与成本/延迟/隐私权衡 | `backend/app/services/llm.py`、`backend/app/services/skill_service.py`、`backend/app/services/recall_service.py`、`model_worker/worker.py`；规划中的 `ml/benchmarks/exp2_hybrid_cascade/` |

## 系统架构全景

```mermaid
flowchart LR
    subgraph Client["前端 Vue 3 应用"]
        UI["招聘工作台 / 候选人详情 / 企业看板"]
    end

    subgraph Backend["FastAPI 后端"]
        API["API 路由与 Pydantic 契约"]
        AUTH["角色与数据范围 SQL：candidate_visibility / provider_scope / task_visibility"]
        RECALL["recall_service：权限前置 -> 三路融合打分"]
        SKILL["skill_service：证据校验与人工核对"]
        MATCH["match_service：快照 -> LLM -> 二次校验落库"]
        IQ["interview_question_service：脱敏快照 -> LLM -> 面试题组"]
        LLM["llm.chat_with_model：主备模型切换"]
        CACHE["L1 进程内 LRU + L2 Redis 向量缓存"]
    end

    subgraph Data["数据层"]
        MYSQL[("MySQL 8.0 InnoDB：业务表与版本号")]
        REDIS[("Redis：限流与向量缓存")]
    end

    subgraph LocalAI["本地小模型 model_worker"]
        LORA["hfl/rbt3 + LoRA：技能抽取 /infer"]
        BGE["BAAI/bge-small-zh-v1.5：向量编码 /embed"]
    end

    subgraph CloudAI["云端 OpenAI 兼容 LLM"]
        CHAT["人岗匹配分析 / 结构化面试题"]
    end

    UI --> API
    API --> AUTH --> MYSQL
    API --> RECALL
    RECALL --> AUTH
    RECALL --> CACHE --> LORA
    CACHE --> BGE
    RECALL --> |"失败降级 TF-IDF"| RECALL
    API --> SKILL --> MYSQL
    SKILL --> |"local_worker 模式"| LORA
    SKILL --> LLM
    API --> MATCH --> MYSQL
    MATCH --> LLM --> CHAT
    API --> IQ --> MYSQL
    IQ --> LLM
    REDIS --- CACHE
```

## ADR 格式规范

每篇 ADR 使用统一结构：

1. **状态（Status）**：`Accepted` / `Proposed` / `Superseded` / `Deprecated`，必要时拆分「现状」与「提案」；
2. **上下文（Context）**：业务约束、数据规模、安全边界与现有实现事实；
3. **决策（Decision）**：采用的方案、关键算法/公式、事务边界与不变量；
4. **流程与图示**：必要时用 Mermaid 描述调用链、锁顺序或降级路径；
5. **后果（Consequences）**：收益、成本、风险与缓解措施；
6. **备选方案（Alternatives）**：被放弃的方案及原因；
7. **代码索引与验证**：仓库相对路径、符号名与对应测试文件。

### 引用约定

- 文件路径一律使用仓库相对路径（如 `backend/app/services/recall_service.py`），不记录本机绝对路径；
- 引用符号时同时给出文件名与函数/类/字段名，避免依赖易变的行号；
- 源码中不存在的类名、配置项或接口不得写入「现状」，只能出现在明确标注的「提案/规划」章节；
- 涉及规划中的离线实验目录时，以 `ml/benchmarks/` 下的规划路径标识，不将其描述为已部署的在线组件。

## 关键术语

| 术语 | 含义 |
| --- | --- |
| 权限前置过滤（Permission-first filtering） | 在相似度计算、Top-K 截断之前，先用参数化 SQL 条件把候选人限定在调用者有权访问的范围内 |
| 三路混合召回 | 语义相似度（BGE）、结构化技能匹配（人工核对状态加权）、基础条件契合度（解析状态/地点/履历完整性）三路加权打分 |
| 乐观锁 | 请求携带期望版本（如 `expected_version`、`expected_skill_revision`、`expected_round`），写入前比对当前行版本，不一致返回 409 |
| 当前读与行锁 | InnoDB 下 `SELECT ... FOR UPDATE` 加排他记录锁并读取最新已提交版本；SQLAlchemy 中配合 `populate_existing()` 绕过会话身份映射旧值 |
| 保存点（Savepoint） | SQLAlchemy `Session.begin_nested()` 在事务内创建的嵌套事务点，用于隔离可预期的唯一键冲突而不回滚外层业务事务 |
| 证据约束（Evidence grounding） | 模型输出的技能证据必须是当前简历版本 `parsed_text` 的逐字连续子串，否则拒绝落库 |
| fail-closed / fail-soft | fail-closed：依赖不可用或校验失败时明确报错并拒绝写入；fail-soft：依赖不可用时自动切换到可接受的降级实现并显式标注引擎 |
| Pre-filter / Post-filter | 向量索引中先按权限限定候选集再检索，或先全局检索再过滤无权结果；后者可能需要过采样弥补候选不足 |
| IDSelector | FAISS 提供的检索子集选择器机制，用于在支持的索引/检索参数上仅对指定 ID 集合打分 |

## 相关文档

- 根目录 `README.md`：系统能力、实测参数、可观测性与部署说明；
- `docs/superpowers/specs/2026-10-26-multi-hunter-duplicate-application-design.md`：多猎头重复投递的权限隔离与并发一致性设计规格；
- `tools/eval_hybrid_recall.py`：当前混合召回三路消融离线评测脚本。
