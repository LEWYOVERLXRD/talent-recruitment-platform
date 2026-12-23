# ADR 004：ANN 向量召回扩容与 FAISS 演进架构

- **状态**：Proposed（FAISS 检索后端、多租户权限过滤与规模压测均为规划方案）；Accepted（当前全量权限加载 + Python 余弦/TF-IDF 为已落地基线）
- **日期**：2026-12-23
- **适用范围**：以岗找人混合语义召回的规模演进与向量检索层选型
- **关键实现（现状）**：`backend/app/services/recall_service.py`、`tools/eval_hybrid_recall.py`
- **规划目录（提案）**：`ml/benchmarks/exp3_hybrid_recall_faiss/`（由离线实验建设，尚未接入在线主链路）

## 上下文（Context）

当前召回实现（见 ADR 001）以简单、可解释、无外部向量库依赖为目标：

1. `_load_candidate_pool` 在一次请求中把调用者可见的全部候选人以 ORM 对象加载到内存（`.order_by(Candidate.id).all()`）；
2. `_materialize_candidates` 用 `in_` 批量预取主简历与技能，避免 N+1，但物化结果仍与池规模 O(N) 成正比；
3. `_candidate_profile_text` 构造候选人画像（最多拼接 `_RESUME_TEXT_CHARS = 1800` 字符的简历正文与基本信息、非 rejected 技能）；
4. `_embed_texts` 在缓存未命中时把所有候选人文本分批（每批 128 条）发送到本机 `/embed`；L1 LRU（`_EMBED_CACHE_MAX = 2048`）与 L2 Redis 可缓解重复文本，但候选人池超过缓存容量或文本频繁变化时仍需重新编码；
5. 余弦打分 `_cosine` 是纯 Python 对 `zip(vec_a, vec_b)` 逐维求和，QPS 随候选人数 × 向量维度线性增长；
6. 降级路径 `_tfidf_cosines` 每次查询都要对全部候选人文本重新分词、统计 DF、构造稀疏向量并逐篇做稀疏余弦，同样是 O(N × 文本长度)；
7. 现有离线评测 `tools/eval_hybrid_recall.py` 只有 6 个岗位 × 18 位候选人，用于验证三路消融，无法评估万级候选池的延迟与内存。

向量模型 `BAAI/bge-small-zh-v1.5` 输出 512 维 CLS 归一化向量（`model_worker/worker.py` 的 `EmbedEngine` 使用 CLS pooling + L2 归一化；`tools/eval_hybrid_recall.py` 的 `BgeEncoder` 同口径）。在归一化前提下，内积等于余弦相似度，适合用内积索引（FlatIP / HNSW-IP）替代逐对余弦。

规模量级预估（仅原始 float32 向量，不含 FAISS 图结构或索引开销）：

| 候选人数 N | 512 维 float32 向量原始内存 | 说明 |
| --- | --- | --- |
| 1,000 | 约 2 MB | 当前 Python 扫描无压力 |
| 10,000 | 约 20 MB | 每次查询 O(N·d) 开始明显，首次编码耗时 |
| 50,000 | 约 98 MB | 全量加载与 JSON/列表对象内存放大显著 |
| 100,000 | 约 195 MB | 需要 ANN 索引、分区与增量更新策略 |

## 决策（Decision，提案部分明确标注为 Proposed）

### 1. 离线验证先行的分阶段演进路线

#### Phase A：评测集扩容与权重定标（Proposed）

在 `ml/benchmarks/exp3_hybrid_recall_faiss/` 建设 `recall_bench_v2`（规划）：

- 40 个岗位 × 240 位候选人，覆盖后端/AI 工程/前端/数据/基础设施/全栈等方向，包含资深/初级、技能同义词、部分匹配与难负例；
- 相关性 0/1/2 三级标注；按岗位严格划分为 `val`（16 岗位）与 `test`（24 岗位），并生成 sha256 清单冻结，防止岗位/模板跨集合泄露；
- 在 `val` 上网格搜索 `(w_vec, w_skill, w_tfidf)` 权重（步长 0.05，和为 1），在 `test` 上对比纯 TF-IDF、纯技能、纯 BGE、等权三路融合与寻优融合，指标包含 Recall@5、Recall@10、MRR@10、NDCG@5、NDCG@10，并用 Paired Bootstrap 评估置信区间与显著性（与 ADR 001 的 5.2 一致）。

#### Phase B：FAISS 规模压测（Proposed）

实现 `ml/benchmarks/exp3_hybrid_recall_faiss/bench_faiss_scaling.py`（规划），对 1,000 / 10,000 / 50,000 / 100,000 候选人（512 维归一化向量）对比三种检索实现：

| 后端 | 说明 | 评估指标 |
| --- | --- | --- |
| `numpy/python_linear` | 当前基线：numpy 矩阵乘或 Python 逐对余弦 | 索引构建耗时、内存、单次查询 P50/P95/P99、QPS、Top-10 结果 |
| `faiss_flat_ip` | `IndexFlatIP` 精确内积检索（暴力但 SIMD 加速） | 同左；作为精确基线，与 HNSW 对比 Recall@10 一致率 |
| `faiss_hnsw` | `IndexHNSWFlat`（内积度量）近似最近邻 | 同左；额外记录图的 `M`、`efConstruction`、`efSearch` 以及相对 FlatIP 的召回损失 |

环境未安装 `faiss` 时脚本应清晰降级，仅运行 numpy/python 基线并标明未执行 FAISS 项；压测结果用于决定是否以及何时引入索引层。

#### Phase C：可选向量索引适配层（Proposed）

在 `backend/app/services/` 规划可选的 FAISS 适配层，但必须满足：

- **默认路径不变**：未安装 `faiss`、未开启配置或指数规模低于阈值时，仍走现有 `_load_candidate_pool` + `_cosine` / `_tfidf_cosines` 链路；
- **零硬依赖**：`faiss` 作为可选依赖，导入失败不影响后端启动与被测的 408+ 用例；
- **权限 SQL 仍是唯一权威**：索引只做排序加速，最终返回的候选人必须仍满足 `candidate_visibility`、`task_visibility`、`provider_scope` 与 `JobAssignment.job_version == Job.version`；不能把授权复制进向量元数据后信任元数据；
- **一致性校验**：索引中的候选向量与主键映射需带模型名与版本（如 `model_worker` 返回的 `model`），模型切换或 `parsed_text`、主简历、技能状态变化时使对应向量失效/重建；
- **可观测**：返回与现有响应兼容的 `retrieval_backend` 字段需扩展为新枚举值（如索引后端名）前，需先升级 `backend/app/schemas/recall.py` 的 `Literal` 与前端展示契约；在适配层上线前保持现有 `bge_local` / `lexical_fallback` 契约不变。

### 2. FAISS 索引选型：FlatIP 与 HNSW

由于 BGE 输出已 L2 归一化，内积与余弦等价，候选实现：

- **`IndexFlatIP`（精确、无近似）**：
  - 优点：召回结果与当前 `_cosine` 精确一致（仅数值误差），无参数调优，适合作为小/中规模（万级以下）或最终重排；
  - 缺点：查询复杂度仍为 O(N·d)，虽然由 C++/SIMD 加速远快于纯 Python，但 10 万级 QPS 与 P99 延迟仍受内存带宽限制；内存为向量原始大小（100k × 512 × 4 ≈ 195 MB）；
  - 工程细节：需要 `candidate_id -> FAISS 内部 id` 双向映射（`IndexIDMap` 或自定义数组），删除/更新可用 `remove_ids` 或逻辑删除后重建。
- **`IndexHNSWFlat`（近似、图索引）**：
  - 优点：查询复杂度近似 O(log N)，内存换延迟，适合 5 万级以上且可接受轻微召回损失的场景；
  - 缺点：构建耗时与内存显著高于 FlatIP（图邻接结构额外开销）；`M`、`efConstruction`、`efSearch` 影响召回率/延迟/内存，需要通过 `ml/benchmarks/exp3_hybrid_recall_faiss/bench_faiss_scaling.py` 在验证集上选型；删除与更新为墓碑/重建成本高，需要版本化快照或后台重建；
  - 一致性：HNSW 的近似召回必须与 FlatIP 精确结果对比 Recall@10 一致率，召回损失超过阈值时不能直接替换默认路径。
- **其他可选（后续评估，不在本期实现）**：IVF-PQ / OPQ 等量化索引可进一步降内存，但会引入额外精度损失、训练步骤与参数敏感度；当前 512 维、十万级规模下优先评估 FlatIP 与 HNSW 足够。

### 3. 多租户权限过滤的索引架构权衡

权限模型（见 ADR 001）不是简单的“用户 ID 过滤”：候选人的可见性取决于 `ServiceProvider` 类型（个人/机构）、机构状态、有效成员关系及角色（`manager`/`staff`）、候选人负责人 `owner_user_id`；任务可见性取决于 `JobAssignment` 的 `status`、`job_version == Job.version`、`owner_user_id` 与 `provider_scope`。这些关系会随时间变化（转派、退出、需求改版、承接结束），且属于关系型状态，难以直接作为静态向量元数据维护。

#### 3.1 Pre-filter（先权限后检索）

流程：执行与 `_load_candidate_pool` 等价（或直接复用）的权限 SQL 得到允许的候选人 ID 集合/主体集合，再在索引中只对该子集检索。

实现形态：

1. **按承接主体分区索引**：为每个 `ServiceProvider`（个人/机构）维护独立的向量集合或索引；查询时先按岗位承接与 `provider_scope` 计算允许的 `provider_id` 集合，只在允许分区内检索；若候选人有负责人可见性限制（机构普通成员只能看自己负责的候选人），分区内再按 `owner_user_id` 过滤或使用 IDSelector。优点是单分区规模小、权限边界清晰、天然隔离租户；缺点是分区多时内存/调度开销、跨机构全局检索需求变化时需调整分区策略、负责人转派需要重建/更新映射。
2. **单索引 + IDSelector**：维护全局索引，查询时用允许的候选 ID 构造选择器（如 FAISS `IDSelectorBatch`），通过支持 `sel` 的 `SearchParameters` 在检索时跳过无权向量；优点是无索引复制、权限即时生效；缺点是允许集合可能很大（需构造大列表并传入 C++，开销随允许集合线性增长），且不同 FAISS 索引类型/版本对 IDSelector 的支持程度不同，需要在目标环境验证；`candidate_id` 到内部 ID 的映射与删除墓碑需额外维护。
3. **小范围直接 Python/FlatIP 精确扫描**：当允许池较小时（例如个人猎头只承接少数候选人），直接对权限 SQL 返回的小池做精确打分比走 ANN 更快更准；可与 ANN 形成“按池大小分流”的混合策略。

Pre-filter 的关键优点：**与现有权限安全语义完全一致**，无权候选人不参与检索、分数与 `pool_size` 统计；缺点是每次查询都要执行权限 SQL 与 ID 收集，若允许集合构造过重会抵消索引收益。

#### 3.2 Post-filter（先检索后过滤）

流程：在全局索引上检索较大的 Top-K'（K' 大于目标 top_k），取出结果后按权限 SQL/允许集合过滤，直到满足 top_k 或达到重试上限。

- 优点：实现简单，权限变化无需重建索引；对全局检索请求友好；
- 缺点：
  1. **候选饥饿/召回损失**：若允许比例很低（如小机构仅能看少数候选人），全局 Top-K' 可能几乎全部被过滤，需要大幅过采样甚至回退到 Pre-filter；动态选择 K' 增加不确定性；
  2. **安全与信息泄露**：即使在应用层过滤后再返回，索引检索阶段仍会对无权候选人向量打分；若未来引入多租户共享索引或可观测日志，需要确保无权记录永不进入日志、缓存或响应；
  3. **浪费计算**：大量打分结果被丢弃，对延迟不利；
  4. **一致性**：过滤时使用的允许集合仍需来自最新权限 SQL，不能使用过期缓存。

#### 3.3 推荐形态：分区 Pre-filter + 分区内 IDSelector/过采样兜底

规划中的目标架构：

```mermaid
flowchart TD
    A["召回请求：job_id + current_user"] --> B["权限 SQL：task_visibility + provider_scope + candidate_visibility"]
    B --> C["得到允许的 provider_id 集合与候选范围"]
    C --> D{"候选池规模 / 部署配置"}
    D -->|小池或未启用 FAISS| E["现有 Python 路径：全量物化 + _cosine 或 _tfidf_cosines"]
    D -->|大池且启用索引| F["按 provider 分区选择索引"]
    F --> G{"分区内权限仍是完整候选集?"}
    G -->|是| H["KNN / FlatIP 直接检索"]
    G -->|否，存在 owner 等子集限制| I["IDSelectorBatch 或过采样 + 权限 SQL 复核"]
    H --> J["返回候选 ID 后按权限 SQL 重查实体并物化主简历/技能"]
    I --> J
    J --> K["三路融合打分：语义 + 技能 + 基础条件，输出 top_k"]
    E --> K
    K --> L["响应标注 retrieval_backend 与 model_used"]
```

要点：

- **权限 SQL 始终是唯一事实来源**：无论索引返回什么 ID，最终都必须通过权限 SQL（`candidate_visibility` / `task_visibility` / `provider_scope`）重查并确认当前有效，才能进入打分与响应；不能信任索引中存储的旧的 `provider_id` / `job_version` 元数据；
- **优先按 provider 分区**：当前猎头召回场景天然以承接主体为授权边界，按 `ServiceProvider` 分区能把搜索空间控制在租户范围内；机构内负责人可见性可用分区内过滤/IDSelector 处理；
- **Job/Assignment 版本动态性**：岗位改版或承接轮次变化会改变哪些 provider 可见，分区选择在查询时由权限 SQL 决定，而不是固化到索引；因此分区索引不必按 `job_version` 复制；
- **IDSelector 使用注意**：构造只包含允许内部 ID 的选择器；验证目标 FAISS 版本对 `IndexFlatIP` / `IndexHNSWFlat` 的 `sel` 支持；若某索引不支持选择器，则退化为分区内后过滤（小分区可控）或小池 Python 精确扫描；
- **删除与更新**：候选人简历解析文本、主简历切换、技能确认/驳回（影响 `_candidate_profile_text`）都会改变向量；需要记录向量来源文本哈希与模型名，增量更新或后台重建；删除候选人时同步清理索引映射（可使用逻辑删除 + 定期重建避免墓碑累积）；
- **缓存协同**：保持 `_embed_texts` 的 L1/L2 缓存作为编码层缓存，索引层只存向量；查询向量用 `is_query=True` 编码；文档向量用同一模型与预处理（非 rejected 技能 + `parsed_text[:1800]`）生成，避免线上/索引分布不一致。

#### 3.4 多租户过滤方案对比

| 维度 | Pre-filter（分区 / IDSelector） | Post-filter（过采样过滤） | 混合（分区 + 分区内过滤） |
| --- | --- | --- | --- |
| 权限安全 | 最强：无权候选人不参与检索 | 弱于 Pre-filter：全局检索阶段会打分无权候选 | 强：租户分区隔离 + 分区内精细化 |
| 小允许集召回 | 无饥饿 | 严重饥饿，需大幅过采样或回退 | 无饥饿 |
| 权限变更实时性 | 查询时 SQL 计算结果，实时 | 实时过滤，但索引可保留旧向量 | 实时 |
| 索引维护复杂度 | 分区多则运维复杂；IDSelector 需映射 | 单索引简单 | 中等 |
| 延迟 | 构造允许集开销 + 受限检索 | 需检索更多 K'，浪费算力 | 通常最优，需调参 |
| 跨租户全局检索 | 需遍历多分区 | 简单 | 需额外聚合 |

### 4. 验收标准与回退策略（Proposed）

引入索引层前必须同时满足：

1. **正确性**：在冻结测试集上，`faiss_flat_ip` 的 Top-10 与现有 `_cosine` 结果一致（允许浮点误差内相同集合/顺序）；`faiss_hnsw` 相对 FlatIP 的 Recall@10 一致率不低于设定阈值（由 benchmarks 确定，例如 0.98 以上，最终阈值以实验结果为准）；
2. **权限回归**：沿用 `backend/tests/test_hybrid_recall.py` 的越权用例，并新增索引路径下的同集合断言（管理员仅猎头库、猎头仅本主体、无权限用户 403、空池返回空）；
3. **性能收益**：在目标规模（如 100k × 512 维）下 P95 延迟、QPS、内存满足预算，且构建/更新成本可接受；
4. **可用性**：`faiss` 缺失、索引损坏或加载失败时自动回退现有 Python 路径或 TF-IDF，并记录指标；
5. **零破坏**：不改变现有响应字段语义与默认路由；所有 408+ 后端测试与前端测试保持通过；模型 worker 仍可独立离线运行。

## 后果（Consequences）

### 正面（若按提案落地）

- 查询从 O(N·d) 纯 Python 循环转为 C++/SIMD 或 ANN，十万级候选池的 P95 延迟与吞吐可显著改善；
- 按 provider 分区与权限前置结合，可在不牺牲安全边界的前提下限制检索空间；
- 离线评测（Recall@K、NDCG、Paired Bootstrap）与压测数据为架构演化提供可量化门槛，避免拍脑袋引入索引依赖。

### 负面与风险

1. **权限与索引双写一致性**：索引中的候选人向量与 MySQL 权限状态、简历/技能版本可能不同步；必须以权限 SQL 最终复核，并定义重建/失效策略；
2. **近似召回质量损失**：HNSW 是近似索引，可能丢失当前 top_k 内相关候选人；需要与 FlatIP 对比一致率并在业务上可接受时启用；
3. **运维复杂度**：新增索引生命周期（构建、持久化、热更新、监控、内存规划），以及可选依赖 `faiss` 的跨平台 wheel 兼容性；当前项目已有 Docker 多架构与纯 Python 优先的依赖约束；
4. **内存放大**：HNSW 图结构、Python 侧映射与缓存可能显著高于原始向量内存估算；
5. **权限过滤实现复杂度**：IDSelector 在不同 FAISS 版本/索引类型的支持差异、动态 owner 权限与转派导致的索引更新，都需要集成测试覆盖；
6. **评测集偏差**：规划评测集 `recall_bench_v2` 与真实简历分布仍有差距，权重与阈值需要在真实脱敏数据上复核。

### 缓解措施

- 默认路径保持现有实现，FAISS 适配层以可选配置开关与特性检测方式接入；
- 将权限 SQL 封装为可复用函数，索引层只消费允许集合，不复制授权规则；
- 建立索引健康指标（构建耗时、内存、查询延迟、回退次数、权限复核失败数）；
- 先 FlatIP 精确基线，再根据压测决定是否启用 HNSW；若启用则保留 FlatIP 作为重排/校验对照；
- 离线 benchmark 与在线回归双门禁，任何默认切换都需更新 ADR 状态与测试。

## 备选方案（Alternatives）

| 方案 | 描述 | 未采用/暂缓原因 |
| --- | --- | --- |
| 继续纯 Python 全量余弦 | 保持当前实现，仅做微优化（numpy 向量化） | 万级以内可行（可作为短期优化），十万级内存与延迟不可扩展；但作为回退基线保留 |
| 直接引入外部向量数据库（如专用向量检索服务） | 由独立服务维护索引、过滤与持久化 | 增加部署与运维组件；多租户权限过滤仍需与业务库同步；当前阶段优先评估进程内 FAISS 的收益与边界 |
| 在 MySQL 中存储向量并用 SQL 计算距离 | 避免额外组件 | 缺乏向量索引与 SIMD 距离计算，性能不佳；MySQL 8.0 向量能力受版本/扩展限制 |
| 仅做 Post-filter 全局索引 | 单索引 + Top-K' 过滤 | 小租户允许集下饥饿严重；检索阶段仍对无权向量打分；安全与效果均不如 Pre-filter |
| 仅按 provider 分区但迁移时全量重建 | 分区索引 + 离线重建 | 适合稳定租户，但简历/技能高频变化时更新成本高；需结合增量更新或批量重建策略 |

## 代码索引与验证

| 文件 | 关键符号 |
| --- | --- |
| `backend/app/services/recall_service.py` | `_load_candidate_pool`、`_materialize_candidates`、`_candidate_profile_text`、`_embed_texts`、`_cosine`、`_tfidf_cosines`、`recall_candidates_for_job`、`_EMBED_CACHE_MAX`、`_RESUME_TEXT_CHARS` |
| `backend/app/services/candidate_access.py` | `candidate_visibility` |
| `backend/app/services/job_access.py` | `provider_scope`、`active_assignment_scope`、`task_visibility` |
| `backend/app/schemas/recall.py` | `CandidateRecallResponse.retrieval_backend`、`CandidateRecallRequest` |
| `model_worker/worker.py` | `EmbedEngine`（CLS pooling + L2 normalize）、`EMBED_MODEL`、`EMBED_MAX_LEN`、`/embed` |
| `backend/app/services/recall_service.py` | `_embed_l2_key`、`_embed_l2_get`、`_embed_l2_put_many`、`_EMBED_CACHE`、`_embed_cache_get`、`_embed_cache_put` |
| `model_worker/worker.py` | `EmbedEngine._cache`、`embed`、`_encode_batch` |
| `tools/eval_hybrid_recall.py` | `BgeEncoder`、`JOBS`、`CANDIDATES`、`run`、`evaluate_ranking`（当前小规模基准） |
| 规划：`ml/benchmarks/exp3_hybrid_recall_faiss/` | `ml/benchmarks/exp3_hybrid_recall_faiss/run_exp3_recall.py`、`ml/benchmarks/exp3_hybrid_recall_faiss/bench_faiss_scaling.py` 与 `recall_bench_v2` 评测集（均为规划文件/资产，由离线实验建设，尚未接入当前在线链路） |
| `backend/tests/test_hybrid_recall.py` | 权限前置、降级、三模式结构测试（索引路径需复用这些断言） |
| `backend/tests/test_production_observability_and_redis.py` | BGE 向量 L2 Redis 缓存命中/回写/异常降级 |

## Phase 2/3 实测更新（FAISS 1k–100k 扩容压测）

- 实现与结果：`ml/benchmarks/exp3_hybrid_recall_faiss/bench_faiss_scaling.py` → `ml/benchmarks/results/exp3_faiss/faiss_scaling_results.json` / `faiss_scaling_summary.md`；可选后端适配层位于 `backend/app/services/vector_index.py`（默认 `numpy`，`faiss_flat_ip` / `faiss_hnsw` 仅在安装 faiss 时启用，默认召回路径未接入）。
- 真实 GPU 主机 CPU 实测（512 维、100 queries/size、HNSW `M=32, efConstruction=200, efSearch=256`、faiss-cpu 1.16.1）：

| n | numpy_linear P50 / memory | faiss_flat_ip P50 / memory / build | faiss_hnsw P50 / memory / build / Top-10 Recall@10 |
| --- | --- | --- | --- |
| 1,000 | 0.027 ms / 1.95 MB | 0.065 ms / 1.95 MB / 0.001 s | 0.152 ms / 2.27 MB / 0.25 s / 1.000 |
| 10,000 | 0.057 ms / 19.53 MB | 0.658 ms / 19.53 MB / 0.004 s | 0.927 ms / 22.71 MB / 1.29 s / 0.965 |
| 50,000 | 0.296 ms / 97.66 MB | 3.605 ms / 97.66 MB / 0.022 s | 1.370 ms / 113.53 MB / 1.96 s / 0.617 |
| 100,000 | 0.515 ms / 195.31 MB | 7.155 ms / 195.31 MB / 0.046 s | 1.147 ms / 227.05 MB / 4.09 s / 0.433 |

- 观察：100k 时 FlatIP 单查询 7.15 ms vs numpy 精确 0.51 ms（小 batch/单 query 下 FAISS 线程与调用开销明显），HNSW 单查询 1.15 ms 但随机 512 维单位向量上 Recall@10 仅 0.433。该合成随机向量分布是 ANN 的最坏情形；因此本 ADR 的结论仍为：**先以 numpy 精确路径保证正确性，FAISS/ANN 仅在真实业务向量分布上按 §4 的 Recall 门槛（≥0.95）重新标定后再启用**，多租户过滤仍按 Pre-filter/IDSelector 方案推进。
- 内存列为 FAISS 估算值（`memory_is_estimate=true`），延迟为单查询逐条实测（非批量吞吐）。
