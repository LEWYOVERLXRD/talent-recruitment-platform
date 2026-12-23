# ADR 001：权限前置的混合语义召回

- **状态**：Accepted（权限前置过滤、三路融合打分、BGE 失败降级为当前实现）；Proposed（基于验证集的网格搜索权重定标）
- **日期**：2026-12-23
- **适用范围**：以岗找人 Top-K 候选人召回接口 `POST /api/v1/jobs/{job_id}/recall-candidates`
- **关键实现**：`backend/app/services/recall_service.py`、`backend/app/services/candidate_access.py`、`backend/app/services/job_access.py`、`backend/app/schemas/recall.py`、`tools/eval_hybrid_recall.py`

## 上下文（Context）

平台面向猎头机构、企业招聘方与求职者，同一份候选人库中同时存在个人猎头档案、机构猎头档案、求职者自助档案以及跨机构转派历史。业务要求「以岗找人」在给定招聘需求（`Job`）下返回可解释的 Top-K 候选人，同时满足以下约束：

1. **多租户数据隔离**：猎头只能召回自己当前有效承接主体（个人或所属机构）可见的候选人；管理员只能召回猎头人才库（`Candidate.provider_id` 非空的档案），不得混入求职者私库；无权用户不得进入召回。
2. **权限不能依赖排序后截断**：如果在全局语义检索取得 Top-K 后再过滤权限，候选池很小或被过滤的比例很高时会出现结果不足、分数侧信道等问题；更严重的是，如果过滤前把无权候选人的文本送进向量服务，会扩大敏感数据暴露面。
3. **可解释与人工可核对**：召回结果需要展示语义相似度、技能命中明细（已确认/待核对/已驳回）与基础条件分，便于猎头判断，而不是只给一个黑盒分数。
4. **本地模型不可用时不阻塞主流程**：BGE 向量服务是可选的本机 worker；未配置、超时、响应结构异常时接口仍应返回可用的词面检索结果，而不是 500。
5. **岗位授权随版本变化**：招聘需求存在 `Job.version`，承接记录存在 `JobAssignment.job_version` 与 `JobAssignment.round_no`；需求条款变更或承接轮次变化后，旧的承接授权不再有效。

当前实现没有引入外部向量数据库，候选池在请求内从 MySQL/InnoDB 读取，经权限 SQL 过滤后在本机完成向量编码与余弦打分。

## 决策（Decision）

### 1. 权限前置 SQL 过滤先于任何语义计算

召回主入口为 `recall_candidates_for_job(db, *, current_user, job_id, payload)`，执行顺序固定为：

```mermaid
flowchart TD
    A["recall_candidates_for_job 入口"] --> B["_require_recall_access：账号启用且角色为 headhunter 或 admin"]
    B --> C["读取 Job 并校验存在性"]
    C --> D{"current_user.role 是 headhunter?"}
    D -->|是| E["task_visibility(current_user) SQL 校验需求承接有效"]
    D -->|否| F["进入候选人池加载"]
    E --> F
    F --> G["_load_candidate_pool：candidate_visibility + 承接主体权限 SQL 过滤"]
    G --> H["_materialize_candidates：批量预取主简历与技能到普通 dict"]
    H --> I["读取 Skill.name 词表后 db.rollback 释放数据库事务"]
    I --> J{"BGE 向量服务可用且模式允许?"}
    J -->|是| K["_embed_texts：L1 LRU / L2 Redis / 本机 /embed"]
    J -->|否| L["_tfidf_cosines：中文 2-gram + 英文词项 TF-IDF"]
    K --> M{"向量编码全部成功?"}
    M -->|否| L
    M -->|是| N["_cosine：语义分 0~100"]
    L --> O["三路融合打分：语义 + 技能 + 基础条件"]
    N --> O
    O --> P["按 hybrid_score 降序取 top_k，组装 reason_summary"]
```

权限条件全部复用统一 SQL 谓词，避免列表、详情、召回各自维护一套授权逻辑：

- `candidate_visibility(user)`（`backend/app/services/candidate_access.py`）：
  - 账号停用返回 `false()`；
  - `admin` 返回 `true()`；
  - `jobseeker` 仅能看到 `Candidate.candidate_user_id == user.id`；
  - `headhunter` 通过 `exists` 子查询校验 `ServiceProvider`：个人主体要求 `kind == "individual"` 且 `user_id == user.id` 且 `Candidate.owner_user_id == user.id`；机构主体要求机构 `status == "active"`、调用者是 `AgencyMember.status == "active"` 成员，且为 `manager` 或 `Candidate.owner_user_id == user.id`。
- `task_visibility(user, same_candidate=...)`（`backend/app/services/job_access.py`）：要求 `Job.status != closed`、`Job.confirmed_at` 与 `Job.confirmed_by` 非空，并存在满足 `active_assignment_scope` 的 `JobAssignment`；`active_assignment_scope` 要求承接 `status == "active"`、`job_version == Job.version`、主体满足 `provider_scope(user, owner=JobAssignment.owner_user_id)`。
- `provider_scope(user, *, owner=None, managers_only=False)`（`backend/app/services/job_access.py`）：个人猎头要求无有效机构成员身份且 `ServiceProvider.user_id == user.id`（并按 `owner` 限定负责人）；机构猎头要求机构有效且调用者为有效成员，按 `owner` 区分为主管或任务负责人。

`_load_candidate_pool(db, *, current_user, job)` 的两个分支：

- **管理员**：`candidate_visibility(current_user)`（管理员恒真）叠加 `Candidate.provider_id.is_not(None)`，限定为猎头人才库档案，排除未归属任何承接主体的求职者自助档案。
- **猎头**：先查询 `JobAssignment.provider_id`，条件为 `JobAssignment.job_id == job.id`、`status == "active"`、`job_version == job.version`、`provider_scope(current_user, owner=JobAssignment.owner_user_id)`；得到允许的 `provider_id` 集合后，再以 `candidate_visibility(current_user)` 与 `Candidate.provider_id.in_(allowed if allowed else [-1])` 查询候选人。当允许集合为空时用 `[-1]` 保证 SQL 恒空而不是放开条件。

主入口还会在执行前对猎头再次用 `task_visibility(current_user)` 校验岗位可见性；`CandidateRecallRequest` 使用 `ConfigDict(extra="forbid")` 限定请求字段为 `top_k`（1~50）与 `mode`（`hybrid` / `semantic` / `lexical`）。

**为什么先过滤再召回**：

1. **安全边界与排序解耦**：授权是数据访问不变量，不应取决于模型分数、Top-K 取值或召回引擎实现；先过滤后，任何后续模型/索引替换都不会改变可见范围。
2. **避免语义侧信道与信息泄露**：无权候选人不会进入向量编码请求，也不会出现在 `pool_size`、分数或 `reason_summary` 中。
3. **避免 Top-K 截断导致结果饥饿**：先过滤得到的池规模直接参与评分与响应，返回的 `pool_size` 与实际参与打分的候选人数一致。
4. **与数据库当前授权保持一致**：过滤条件直接读取 `Job.version` 与当前有效的 `JobAssignment`，需求改版或承接失效后不会继续使用旧授权。

### 2. 数据物化与事务边界

`_materialize_candidates(db, candidates)` 一次性批量预取数据，避免 N+1 查询：

- 主简历：按 `Resume.candidate_id.in_(cand_ids)` 且 `is_primary` 为真查询，按 `version` 降序取每个候选人的最新主简历；
- 技能：按 `ResumeSkill.resume_id.in_(resume_ids)` 连接 `Skill` 读取 `(name, review_status)`；
- 生成普通 `dict` 列表，包含 `id`、`name`、`current_position`、`current_company`、`years_of_experience`、`education`、`expected_location`、`resume_id`、`parsed`（`parse_status == ParseStatus.success`）、`parsed_text`、`skills`。

在调用本机 `/embed` 之前，`recall_candidates_for_job` 读取岗位 `job_data` 与全量 `Skill.name` 词表，然后执行 `db.rollback()` 释放数据库事务连接，再发起外部 HTTP 请求。这一事务边界与 ADR 002 的原则一致：外部网络调用期间不持有数据库事务与行锁。

文本构造与脱敏：

- `_job_query_text(job_data)` 拼接 `title`、`department`、`location`、`requirements`、`description`，经 `_sanitize_text` 处理；
- `_candidate_profile_text(profile)` 拼接当前职位、当前公司、学历、`N年经验`、期望地点、非 `rejected` 技能名与 `parsed_text[:_RESUME_TEXT_CHARS]`（`_RESUME_TEXT_CHARS = 1800`），再经 `_sanitize_text` 处理；若仍为空则退化为候选人姓名或占位文本；
- `_sanitize_text` 实现在 `backend/app/services/interview_question_service.py`，移除邮箱、手机号、座机（含全角、Unicode 连字符与点分隔变体），替换为 `[已脱敏邮箱]` / `[已脱敏电话]`；召回日志不打印正文。

### 3. 三路混合召回设计

#### 3.1 第一路：语义相似度（semantic）

- 当 `mode in ("hybrid", "semantic")` 且 `EMBED_WORKER_URL`（未配置时回退到 `SKILL_WORKER_URL`）非空、候选池与岗位文本非空时，调用 `_embed_texts`：
  - 岗位文本以 `is_query=True` 发送，候选人画像以 `is_query=False` 批量发送；
  - 缓存键 `scope` 为 `q` 或 `d`，文本哈希为 `sha256(f"{scope}:{text}")`；
  - **L1 进程内缓存**：`_EMBED_CACHE`（`OrderedDict`，上限 `_EMBED_CACHE_MAX = 2048`，`_EMBED_CACHE_LOCK` 保护，命中后 `move_to_end`）；
  - **L2 Redis 共享缓存**：键 `_embed_l2_key(model, text_hash)` 形如 `embed:v1:{model}:{text_sha256}`，TTL 取 `EMBED_CACHE_TTL_SECONDS`（默认 86400 秒），L2 命中回填 L1；Redis 未配置或异常时静默降级；
  - 未命中缓存的文本按每批 128 条 POST 到 `{embed_url}/embed`，请求体 `{"texts": [...], "is_query": bool}`；超时取 `EMBED_WORKER_TIMEOUT_SECONDS`（默认 15 秒）；
  - worker 返回 `{"model", "dim", "vectors"}`，校验向量条数与每条非空；更新 `_LAST_EMBED_MODEL`；任何失败返回 `(None, None)` 触发词面降级。
- 语义分由 `_cosine(vec_a, vec_b)` 计算：点积除以欧氏范数乘积，并裁剪到 `[0, 1]`，再乘以 100 保留 1 位小数。权重向量已做 L2 归一化时点积等价于余弦相似度；实现中仍做范数保护与负值裁剪。

#### 3.2 第二路：结构化技能匹配（skill）

- `_extract_job_keywords(job_text, skill_table_terms, pool_terms)` 汇总三类词表：
  1. `Skill` 表全部技能名（`skill_table_terms`）；
  2. 池内候选人非 `rejected` 技能名（`pool_terms`）；
  3. 内置 `_COMMON_TECH_TERMS` 常见技术词表（如 Python、Java、Go、Redis、Kafka、Docker、Kubernetes、K8s、LoRA、FastAPI、Vue、React、微服务、高并发等）。
  词项经 `_normalize_term` 标准化后，用 `_term_in_text` 在岗位文本小写串中匹配：ASCII 词项使用带边界的正则 `(?<![a-z0-9])...(?![a-z0-9])`，避免 `Go` 命中 `Google` 之类的子串，中文词项直接子串匹配；长度限制与去重后输出 `job_keywords`。
- `_match_candidate_skills(skills, job_keywords)` 把候选人技能按 `review_status` 分为 `confirmed`、`unreviewed`、`rejected` 三组，并与岗位关键词取交集（按标准化名比较，保留展示名）。
- 技能分公式（`recall_candidates_for_job` 内计算）：

```text
skill_score = min(1.0, (len(confirmed) * 1.0 + len(unreviewed) * 0.6) / max(1, len(job_keywords))) * 100
```

`rejected` 技能不计分；已由人工确认的技能权重高于待核对技能；分母使用岗位关键词总数，使“命中比例”可比较。

#### 3.3 第三路：基础条件契合（meta）

`meta_score` 由三个固定条件组成，再裁剪到 `[0, 1]` 乘以 100：

| 条件 | 权重 |
| --- | --- |
| 主简历解析成功（`profile["parsed"]`） | 0.5 |
| `_location_matches(job.location, candidate.expected_location)`（岗位地点为空视为不限；岗位地点非空而期望地点为空时不匹配；否则双向子串包含） | 0.3 |
| 有当前职位或工作年限（`current_position` 非空或 `years_of_experience is not None`） | 0.2 |

#### 3.4 融合公式与分模式行为

| 场景 | 融合公式 | 说明 |
| --- | --- | --- |
| `mode == "hybrid"` 且有抽取技能且有岗位关键词 | `0.55 * semantic_score + 0.35 * skill_score + 0.10 * meta_score` | 默认主路径；语义相似度为主，已核对技能提供结构化纠偏，基础条件兜底排序 |
| `mode == "hybrid"`，但无抽取技能或无岗位关键词 | `0.85 * semantic_score + 0.15 * meta_score` | 缺少技能信号时退化为语义 + 基础条件，避免技能分恒 0 放大失真 |
| `mode == "semantic"` 或 `mode == "lexical"` | `primary = semantic_score` | 直接按对应检索相似度排序；`lexical` 模式跳过 `/embed` 走词面降级路径 |

排序按 `hybrid_score` 降序（Python `sort` 稳定，同分保持原顺序），截取 `scored[:payload.top_k]`。响应 `RecallCandidateItem` 暴露：

- `hybrid_score`、`semantic_score`、`skill_score`、`meta_score`；
- `matched_confirmed_skills`、`matched_unreviewed_skills`、`excluded_rejected_skills`、`has_extracted_skills`；
- `reason_summary` 由 `_reason_summary` 生成，按检索后端使用「语义相似度」或「词面相似度」标签，并列出命中/待核对/已排除技能。

这样便于猎头理解分数来源，也便于将人工核对结果反馈到召回排序（确认技能加权更高，驳回技能显式排除）。

### 4. BGE 失败自动降级为纯 Python TF-IDF

当以下任一情况发生时，`semantic_scores` 保持 `None` 并进入词面降级：

- `mode == "lexical"`，或未配置 `EMBED_WORKER_URL` / `SKILL_WORKER_URL`；
- worker HTTP 调用异常、超时、非 2xx、响应缺少向量或向量数量与文本数不一致；
- 候选池为空或岗位文本为空。

降级实现 `_tfidf_cosines(query_text, doc_texts)`：

1. `_lexical_tokens(text)`：中文连续片段切分为 2-gram（单字保留单字），英文数字片段按 `[a-z0-9]+` 分词；
2. 文档集为全部候选人文本加上查询文本，计算每篇文档内词频 `count / len(tokens)` 与平滑 IDF `log((total + 1) / (df + 1)) + 1.0`；
3. 稀疏余弦 `sparse_cosine` 在稀疏字典上做点积与范数归一化，裁剪到 `[0, 1]` 再乘以 100。

降级后响应明确标注：

- `retrieval_backend = "lexical_fallback"`；
- `model_used = _LEXICAL_FALLBACK_MODEL`（`tfidf-char-ngram-fallback`）。

BGE 成功时响应标注 `retrieval_backend = "bge_local"`，`model_used` 取 worker 返回模型名，缺省为 `_DEFAULT_EMBED_MODEL`（`BAAI/bge-small-zh-v1.5`）。接口永不因向量服务故障返回 500，符合 ADR 003 的 fail-soft 降级原则。

### 5. 权重定标：现状与验证集网格搜索方案

#### 5.1 现状：固定权重 + 小规模离线消融评测

当前线上权重是**硬编码常量**（`0.55 / 0.35 / 0.10`，无技能或无关键词时 `0.85 / 0.15`），根目录 `README.md` 与 `backend/app/services/recall_service.py` 保持一致。仓库提供 `tools/eval_hybrid_recall.py` 做离线三路消融对照：

- 基准：内置 `JOBS` 6 个高端招聘岗位 × `CANDIDATES` 18 位候选人；
  - 8 位真实匹配专家（同义表达、少用 JD 原词）；
  - 6 位高难度 Hard Negative（大量复述 JD 关键词但属于未来计划/否定/非研发岗位，技能经标注为 `rejected`）；
  - 4 位其他领域常规干扰候选人。
- 策略：`lexical`（原始画像 TF-IDF）、`semantic`（原始画像 BGE 余弦）、`hybrid`（使用 `hybrid_candidate_text`，即非 `rejected` 技能名进入编码文本，并叠加 `hybrid_scores`：`0.55 * sem + 0.35 * skill + 0.10 * meta`，无技能时 `0.85 * sem + 0.15 * meta`）。
- 指标：`evaluate_ranking` 计算 Recall@3、Recall@5、MRR、NDCG@5；`run` 汇总各策略平均值与平均查询耗时（`avg_query_ms`），`render_markdown` 输出对比表。
- 运行方式：`python tools/eval_hybrid_recall.py`（需要本机 BGE 离线缓存）、`--lexical-only`（不加载 BGE 的快速烟测）、`--json`（结果落盘）。

该脚本的作用是验证三路设计在含 Hard Negative 的小样本上优于纯词面/纯语义基线，并固定评测口径；它**不是**自动化权重寻优器，脚本内没有网格搜索逻辑。

#### 5.2 提案：验证集网格搜索权重定标（Proposed）

为避免在小样本上过拟合，规划在 `ml/benchmarks/exp3_hybrid_recall_faiss/`（Phase 1 规划中的离线实验目录）实现更大规模的权重定标：

1. **评测集**：构造 `recall_bench_v2`，规模为 40 个岗位 × 240 位候选人，覆盖后端、AI 工程、前端、数据、基础设施、全栈等方向，包含资深/初级匹配、技能同义词、部分匹配与难负例；相关性标注为 0/1/2 三级。
2. **严格隔离划分**：按岗位维度划分为 `val`（16 个岗位）与 `test`（24 个岗位），生成 sha256 清单冻结，避免同岗位/同模板跨集合泄露。
3. **网格搜索**：仅在 `val` 上以步长 0.05 搜索满足 `w_vec + w_skill + w_tfidf = 1` 的三元组，最大化目标排序指标（建议以 MRR@10 / NDCG@10 为主，Recall@5 为约束）。
4. **独立测试与显著性**：在冻结的 `test` 上对比五路系统——纯 TF-IDF、纯技能结构化匹配、纯 BGE 向量、等权三路融合、验证集寻优融合；报告 Recall@5、Recall@10、MRR@10、NDCG@5、NDCG@10，并用 Paired Bootstrap 给出置信区间与显著性检验。
5. **与线上口径对齐（必须显式决策）**：当前线上三路是「语义 + 技能 + meta」，TF-IDF 仅在 BGE 不可用时作为降级通道；而规划中的 exp3 融合通道是「向量 + 技能 + TF-IDF」。落地寻优结果前需要明确：
   - 方案 A：保持线上 meta 权重为固定项（或纳入网格作为第四维），把 TF-IDF 作为降级或附加通道；
   - 方案 B：把离线三路权重映射为线上配置（例如 `SEMANTIC_WEIGHT` / `SKILL_WEIGHT` / `META_WEIGHT` 配置化），并在离线评测中同口径复现 meta 分；
   - 无论选择哪种，都需要在 `docs/adr/001` 更新常量来源与评测证据，并补充对应单元测试。
6. **冻结与回归**：选定权重后写入单一配置入口，回归 `backend/tests/test_hybrid_recall.py` 的排序与降级用例，并在后续模型/词表变化时重新跑 val/test 校验。

> 说明：上述 `recall_bench_v2`、网格搜索与 Paired Bootstrap 属于规划/提案内容，相关脚本不在当前 `backend/app/services/recall_service.py` 中；当前实现仍使用固定权重。

## 后果（Consequences）

### 正面

- **安全默认值**：权限 SQL 先于一切打分，`backend/tests/test_hybrid_recall.py` 覆盖了非召回角色 403、未承接猎头 403、猎头候选池按承接主体限定、管理员仅见猎头人才库、不混入求职者私库等边界。
- **可解释性与人工反馈闭环**：`reason_summary` 与技能明细让猎头能区分「语义相近」与「已确认技能命中」；人工确认/驳回结果通过 `ResumeSkill.review_status` 直接影响技能分与向量文本（`rejected` 被排除）。
- **可用性**：BGE worker 未配置或异常时接口返回 `lexical_fallback` 结果；缓存（L1/L2）减少重复外发 `/embed` 与重复计算。
- **低运维成本**：无额外向量库依赖，离线测试与本地演示均可运行。

### 负面与风险

1. **全量加载与 O(N) 打分**：`_load_candidate_pool` 加载所有可见候选、`_materialize_candidates` 读取相关简历与技能、`_embed_texts` 首次需编码全部候选人文本、`_cosine` 为纯 Python 逐维循环、`_tfidf_cosines` 每次重建语料 DF。池规模上升到万级/十万级时延迟与内存显著增长（详见 ADR 004）。
2. **固定权重缺乏数据驱动定标**：`0.55/0.35/0.10` 来自离线小样本基准与人工经验，未在大规模独立验证集上网格搜索；不同岗位族、不同技能分布下的最优权重可能不同。
3. **权限 SQL 与业务查询的一致性依赖复用**：`_load_candidate_pool` 同时使用 `candidate_visibility`、`provider_scope`、`task_visibility`；若未来新增角色或归属变更路径，必须同步更新这些 SQL 谓词，否则存在越权或漏召回风险。
4. **缓存键细节**：L1 键为 `sha256(f"{scope}:{text}")`，未包含模型名；L2 键包含模型名。若在同进程内切换嵌入模型且未重启或清空 `_EMBED_CACHE`，存在命中旧模型向量的风险；上线切换模型时应清理 L1/L2 缓存并确认维度一致。
5. **私有辅助函数跨服务复用**：`recall_service` 直接导入 `interview_question_service._sanitize_text`，属于私有符号跨模块耦合，后续若重构脱敏实现需保持兼容或迁移到公共模块。
6. **离线评测口径差异**：`tools/eval_hybrid_recall.py` 的 `meta_score` 使用 `resume_text` 是否存在而非线上 `parsed` 标志，且未处理线上 `_location_matches` 对空值的所有分支；线上与离线指标不能简单等同。

### 缓解措施

- 对候选池规模设置可观测的 `pool_size`、`elapsed_ms` 响应字段，并规划在 ADR 004 的索引方案中引入权限过滤与分批检索；
- 权重定标按 5.2 在独立 `test` 集验证后再替换常量，并保留消融表；
- 将候选池与技能词表查询、脱敏函数抽取到公共模块，减少重复逻辑；
- 模型切换流程中加入缓存清空与回归测试。

## 备选方案（Alternatives）

| 方案 | 描述 | 未采用原因 |
| --- | --- | --- |
| 先全局向量召回再按权限过滤（Post-filter） | 对全库做 BGE Top-K，再剔除无权候选人 | 无权候选人文本仍会被编码/检索，扩大数据暴露面；当有权比例低时 Top-K 结果不足；分数与 `pool_size` 可能泄露信息 |
| 纯向量召回 | 只按 `semantic_score` 排序 | 对否定/计划类 Hard Negative 与同义词泛化不足；缺少技能人工核对信号；可解释性差 |
| 纯词面 TF-IDF | 只做中文 2-gram + 英文词项匹配 | 对跨词表同义表达（如「低秩适配」与 LoRA）召回弱；因此仅作为 BGE 降级路径 |
| 直接用数据库全文索引/搜索引擎 | 在 MySQL 或外部搜索引擎做检索 | 引入额外基础设施与运维复杂度；当前数据规模下收益有限；权限过滤仍需与业务表关联 |
| 引入外部向量数据库 | 在应用外维护向量索引与元数据 | 当前阶段候选池规模与部署形态不需要；权限模型复杂，容易把授权分散到两处；演化方案见 ADR 004 |

## 代码索引与验证

| 文件 | 关键符号 |
| --- | --- |
| `backend/app/services/recall_service.py` | `recall_candidates_for_job`、`_require_recall_access`、`_load_candidate_pool`、`_materialize_candidates`、`_job_query_text`、`_candidate_profile_text`、`_embed_texts`、`_cosine`、`_tfidf_cosines`、`_extract_job_keywords`、`_match_candidate_skills`、`_location_matches`、`_reason_summary`、`_COMMON_TECH_TERMS`、`_RESUME_TEXT_CHARS`、`_EMBED_CACHE` |
| `backend/app/services/candidate_access.py` | `candidate_visibility`、`can_access_candidate` |
| `backend/app/services/job_access.py` | `provider_scope`、`active_assignment_scope`、`task_visibility` |
| `backend/app/services/interview_question_service.py` | `_sanitize_text` |
| `backend/app/schemas/recall.py` | `CandidateRecallRequest`、`RecallCandidateItem`、`CandidateRecallResponse` |
| `backend/app/api/v1/endpoints/jobs.py` | `recall_candidates` |
| `backend/app/core/config.py` | `EMBED_WORKER_URL`、`EMBED_WORKER_TIMEOUT_SECONDS`、`SKILL_WORKER_URL`、`EMBED_CACHE_TTL_SECONDS`、`REDIS_URL` |
| `tools/eval_hybrid_recall.py` | `JOBS`、`CANDIDATES`、`BgeEncoder`、`hybrid_scores`、`skill_score`、`meta_score`、`evaluate_ranking`、`run` |
| `backend/tests/test_hybrid_recall.py` | 权限前置、BGE 主路径与脱敏、L1/L2 缓存（`backend/tests/test_production_observability_and_redis.py`）、词面降级、三模式结构测试 |
| `backend/tests/test_production_observability_and_redis.py` | BGE 向量 L2 Redis 命中/回写/异常静默降级用例 |

## Phase 2/3 实测更新（Exp3 权重寻优与召回基准）

- 可复现实验位于 `ml/benchmarks/exp3_hybrid_recall_faiss/`（`run_exp3_recall.py`、`gen_dataset.py`），真实 GPU/CPU 输出落盘在 `ml/benchmarks/results/exp3_recall/exp3_results.json` 与 `exp3_summary.md`，汇总见 `ml/benchmarks/RESULTS.md`。
- 在冻结 `recall_bench_v2` 上按 0.05 步长对 231 组 `(w_vec, w_skill, w_tfidf)`（和为 1）做 val（16 岗位）网格搜索，最优权重被选为 `(0.00, 1.00, 0.00)`；独立 test（24 岗位 × 240 候选人）NDCG@10：TF-IDF 0.7976、技能结构化 **0.9660**、原始 `BAAI/bge-small-zh-v1.5` 0.5213、等权融合 0.9551、验证集寻优融合 **0.9660**（技能相对 BGE-only 的 NDCG@10 差 +0.4447，p≈0.000；等权融合相对 BGE-only +0.4338，p≈0.000；寻优融合与等权融合无显著差异）。
- 结论边界：该合成基准中技能结构化信号占主导，且线上 `recall_service` 第三路为 `meta_score`（0.55/0.35/0.10），与 Exp3 的 `w_tfidf` 口径不同；因此本次实验完成的是**可复现的定标方法与消融证据**，未直接修改线上权重常量。后续如需替换，需在真实岗位/简历分布上按本文 §5.2 流程重新搜索并同步 ADR 与单测。
- 实测同时确认 BGE 编码器可完全用 `transformers` 实现（`run_exp3_recall.HFEmbedder`，`use_kernels=False`），无需 `sentence-transformers` 依赖。
