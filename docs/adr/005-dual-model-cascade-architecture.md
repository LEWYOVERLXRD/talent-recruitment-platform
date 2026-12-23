# ADR 005：大小模型协同与置信度路由级联架构

- **状态**：Accepted（本地 LoRA 技能抽取、本地 BGE 语义召回与云端 LLM 深度任务的分工与主备切换）；Proposed（置信度路由级联、置信度输出协议扩展与 Pareto 评估）
- **日期**：2026-12-23
- **适用范围**：平台三层 AI 能力的分工、成本/延迟/隐私/准确率权衡，以及面向技能抽取的大小模型级联演进
- **关键实现（现状）**：`backend/app/services/llm.py`、`backend/app/services/skill_service.py`、`backend/app/services/recall_service.py`、`model_worker/worker.py`、`backend/app/core/config.py`、`backend/app/core/observability.py`
- **规划目录（提案）**：`ml/benchmarks/exp2_hybrid_cascade/`（离线四路对照与 Pareto 评估，尚未接入主链路）

## 上下文（Context）

招聘平台同时面对三类 AI 需求，它们在调用频率、延迟容忍、隐私敏感度与准确率要求上差异显著：

| 任务 | 调用频率 | 输入特点 | 主要约束 |
| --- | --- | --- | --- |
| 简历技能抽取 | 高（每份新简历/重抽） | 长文本、含否定/计划/团队归属等语境、含联系方式 | 需要原文偏移证据、可审计、低成本、低延迟、隐私敏感 |
| 以岗找人语义召回 | 高（猎头反复搜索） | 岗位文本 + 批量候选人画像 | 低延迟、可解释、本地向量模型、权限前置过滤 |
| 人岗匹配分析 | 低频按需 | 岗位 + 候选人 + 简历 + 已核对技能 | 准确率与解释性要求高，可接受秒级延迟与调用成本 |
| 企业面试题生成 | 低频按需 | 固定交付快照（脱敏） | 结构化输出、隐私、基于已确认技能 |

现有实现把高频、可本地化、需要证据定位的任务交给本地小模型，把低频、需要更强推理与生成能力的任务交给云端 LLM：

- **本地微调小模型**：`model_worker/worker.py` 使用基座 `hfl/rbt3` + 自训 LoRA（`MODEL_ID = "hfl/rbt3+lora-r8-alpha16(thesis-lora-compare)"`）在本地回环 HTTP 服务提供 `/infer`；`skill_service` 通过 `SKILL_EXTRACT_BACKEND="local_worker"` 与 `SKILL_WORKER_URL` 接入；
- **本地向量模型**：同一 worker 的 `EmbedEngine` 使用 `BAAI/bge-small-zh-v1.5`（`EMBED_MODEL`）提供 `/embed`，`recall_service` 通过 `EMBED_WORKER_URL`（留空时复用 `SKILL_WORKER_URL`）接入，失败降级 TF-IDF；
- **云端 LLM**：`backend/app/services/llm.py` 通过 OpenAI 兼容客户端调用 `settings.LLM_MODEL`，配置 `LLM_FALLBACK_MODEL` 时支持主备切换；用于 `match_service.run_match` 与 `interview_question_service.generate_interview_questions`；
- **隐私与人工边界**：`README.md` 声明“AI 仅给出辅助依据，不做自动录用决策”；技能需人工核对；面试题仅基于脱敏固定快照生成；召回与面试题链路对联系方式脱敏；结构化访问日志不记录正文；
- **可观测与限流**：`record_llm_call` 统计模型尝试次数、状态、是否 fallback 与耗时；AI 写接口（匹配、面试题、召回、技能抽取）在 `rate_limit.classify_bucket` 中归入 `ai` 桶（默认 `RATE_LIMIT_AI_PER_MIN = 15`）；
- **现状局限**：`model_worker` 当前 `/infer` 返回的 `mentions` 只含 `skill`、`start`、`end`、`label`、`evidence_sentence`（见 `InferEngine.infer`），没有逐条置信度分数；同时 README 中的技能抽取 F1（挑战测试集小样本）明确标注不代表真实全量简历泛化性能。因此目前无法直接基于小模型置信度做路由。

## 决策（Decision）

### 1. 已落地分工：高频本地小模型 + 低频云端 LLM（Accepted）

```mermaid
flowchart LR
    subgraph High["高频、低延迟、隐私敏感"]
        EXTRACT["技能抽取：本地 hfl/rbt3 + LoRA /infer"]
        EMBED["语义召回：本地 BAAI/bge-small-zh-v1.5 /embed"]
    end

    subgraph Low["低频、按需、重推理"]
        MATCH["人岗匹配分析：云端 LLM"]
        IQ["企业面试题：云端 LLM"]
    end

    subgraph Guard["统一约束"]
        EVIDENCE["原文证据校验 + 人工核对"]
        SANITIZE["输入脱敏 + 固定快照"]
        FAILOVER["LLM 主备切换 + 超时/错误语义"]
        OBS["Prometheus 指标 + 限流"]
    end

    EXTRACT --> EVIDENCE
    EMBED --> SANITIZE
    MATCH --> FAILOVER
    IQ --> FAILOVER
    EVIDENCE --> OBS
    SANITIZE --> OBS
```

具体实现依据：

- **本地 LoRA 抽取**：
  - `skill_service.fetch_local_worker_items` 仅接受 `WORKER_ALLOWED_LABELS` 中的标签，只有 `explicit_use` 落库；调用超时返回 504、连接/结构异常返回 502，且明确不回退到云端 LLM；
  - `model_worker/worker.py` 的 `InferEngine.infer` 按句子分段（`chunk_text`，`CHUNK_CHAR_LIMIT=140`，超长句 16 字符重叠滑窗），偏移映射回全文并校验原文一致；
  - 抽取后统一经过 `parse_extraction` / `fetch_local_worker_items` 的结构校验、噪声过滤与 `validate_evidence` 证据校验，再以 `unreviewed` 状态等待人工确认或驳回。
- **本地 BGE 召回**：`recall_service` 在三路融合中的语义分由 BGE 向量余弦计算；`EmbedWorker` 失败自动降级 TF-IDF，响应标注 `retrieval_backend` 与 `model_used`。
- **云端 LLM 主备**：`llm._candidates()` 返回主模型与可选备用模型；`chat_with_model` 返回 `ChatResult(content, model_used)`，超时映射 504、错误映射 502 且不暴露上游细节；`record_llm_call` 记录 `model`、`status`、`is_fallback`、`duration_seconds`；业务落库记录实际 `model_used`（`MatchAnalysis.model_used`、`InterviewQuestionSet.model_used`、`ResumeSkill.model_used`）。

**为何这样分工**：

1. **成本与延迟**：技能抽取与召回是高频操作，若每次都调用云端大模型，费用与延迟不可控；本地 rbt3+LoRA（38M 级参数量、适配器 317.8 KB、CPU 可加载）与 BGE-small 能在本地完成高频任务。
2. **隐私**：简历正文与候选人画像尽量留在本机/本地 worker，只有低频且经过处理（面试题为脱敏固定快照；匹配为固定输入快照）的数据才发送云端。
3. **可审计与证据**：本地小模型输出可映射回原文偏移，便于前端高亮与人工核对；大模型用于开放式分析与生成任务。
4. **失败隔离**：本地 worker 故障不阻塞召回（降级 TF-IDF），但技能抽取在 `local_worker` 模式下 fail-closed；云端 LLM 故障有主备切换，不影响本地能力。

### 2. 提案：置信度路由级联（Proposed）

#### 2.1 目标

在技能抽取场景引入“小模型优先、低置信度样本上送大模型精校”的级联：

- 高置信度样本由本地 LoRA 直接产出（低延迟、低成本、数据不出本机）；
- 低置信度样本（或易错语境样本）路由给云端 LLM 精校（提升准确率，尤其是否定/未来计划/团队归属等 Hard Negative 与复杂语境）；
- 在准确率、否定误报率、LLM 路由比例、延迟与成本之间形成可量化的 Pareto 前沿，并通过阈值 `tau` 选择工作点。

#### 2.2 规划中的离线评估（`ml/benchmarks/exp2_hybrid_cascade/`，Proposed）

在 Exp 1 冻结的 `test` 集（技能抽取基准）上统一对比四套系统：

| 系统 | 描述 |
| --- | --- |
| `sys1_dict` | 规则词典基线 |
| `sys2_small_lora` | Exp 1 训练出的最优本地小模型 LoRA；输出每个预测 span 的置信度分数，支持 CPU 与 GPU 延迟实测 |
| `sys3_llm` | 纯 LLM 抽取：支持 `--backend hf_local --model Qwen/Qwen2.5-7B-Instruct` 离线/本地真跑（0-shot 与 3-shot）及 `--backend openai_compat` 兼容后端；严格 JSON 解析、原文 span 精确回溯校验、token 计数与推理 P50/P95 耗时 |
| `sys4_cascade` | 置信度路由级联：小模型 `conf >= tau` 且非易错语境直接返回，低置信样本路由给 LLM 精校；扫描 `tau ∈ [0.50, 0.60, 0.70, 0.80, 0.85, 0.90, 0.95]` |

输出 Pareto 表至少包含：端到端 F1、否定误报率、LLM 路由占比（%）、平均/P95 延迟、按公开 API 单价估算的每千份简历成本；同时记录按语境标签（否定、未来计划、团队归属等）的路由分布，避免高置信度 Hard Negative 被错误直接放行。

#### 2.3 在线级联架构（Proposed）

```mermaid
flowchart TD
    A["简历正文（已解析版本）"] --> B["本地小模型 /infer（rbt3 + LoRA）"]
    B --> C["提取候选技能 span + 语境标签 + 置信度分数"]
    C --> D{"全部 span 满足 conf >= tau 且非易错语境?"}
    D -->|是：高置信| E["结构与证据校验：逐字原文子串、噪声过滤、80 项上限"]
    D -->|否：存在低置信或易错语境| F["仅对低置信片段/整份简历构造脱敏输入"]
    F --> G["云端 LLM 精校（OpenAI 兼容接口，主备切换）"]
    G --> H["严格 JSON 解析 + 原文 span 精确回溯 + 证据校验"]
    E --> I["合并去重：保留人工可核对明细"]
    H --> I
    I --> J["写入 ResumeSkill(review_status=unreviewed) 或返回失败"]
    J --> K["人工核对：confirmed / rejected / 新增"]
    K --> L["召回与匹配使用人工核对后的技能"]
```

设计要点（提案）：

1. **置信度来源与校准**：当前 `/infer` 返回不含分数。需要扩展 worker 协议，返回逐 span 置信度（例如基于 token 级标签概率、span 平均/最小概率、类别 margin 或序列打分，具体实现以小模型训练头为准）；在独立 dev 集上做校准（如 temperature scaling / isotonic 或按标签分位数阈值），使不同语境标签（尤其否定/计划）的阈值有可解释的覆盖率与准确率；置信度协议扩展需保持旧字段兼容，且在未提供置信度时控制器回退到现有“全部走单一路径”行为。
2. **路由粒度**：可先采用文档级路由（整份简历有任意低置信 span 则整份送 LLM），再演进到片段级路由（仅将低置信句子或 span 上下文送 LLM 精校，降低 token 成本）；片段级需要保证返回证据仍能映射到完整原文并通过 `validate_evidence`。
3. **易错语境优先**：对 `explicit_negation`、`future_plan`、团队归属/他人负责等语境标签，即使置信度较高也可配置强制路由或更严格阈值（离线实验需验证其误报收益与成本）。
4. **一致性与审计**：无论级联哪条路径，最终都必须经过与现有相同的证据校验与人工核对；落库记录实际来源（模型标识/路由路径）以便审计；LLM 输出不得绕过结构校验直接写入。
5. **失败策略**：
   - 本地小模型不可用（`local_worker` 模式）保持现有 fail-closed，不自动切换到云端 LLM；
   - 需要路由到 LLM 但云端不可用（主备均失败、超时）：应明确失败或降级为“标记待人工处理”，不得把低置信结果伪装为高置信结果写入；具体策略（返回 502/504 或保存带 `route_status=pending_llm` 的草稿）需结合产品交互确定；
   - 高置信本地结果在 LLM 不可用时仍可写入 `unreviewed` 并等待人工核对，但需记录模型来源与未经过 LLM 的事实。
6. **隐私**：高置信路径完全本地处理，数据不出本机；低置信路由到云端前需对正文进行联系方式脱敏（复用/抽取统一 `_sanitize_text`），并仅携带必要片段；固定快照与审计记录中保留路由依据。
7. **监控**：路由比例、各路径成功率、P50/P95 延迟、人工驳回率、按语境标签的误报率、LLM token 成本均纳入指标（现有 Prometheus 体系可扩展）。

#### 2.4 阈值选择与成本估算方法

在离线 Pareto 表中，以 F1/否定误报率为质量轴，以路由占比、P95 延迟、每千份简历成本为成本轴：

```text
每千份简历成本 ≈ 路由占比 × 每份路由样本的平均 LLM token 成本 × 1000
```

最终 `tau` 不应只按平均 F1 选择，需满足业务约束（例如否定误报率上限、P95 延迟上限、预算上限）后取 Pareto 拐点；上线前在影子模式记录路由决策与人工核对结果，确认与离线评估一致后再切换流量。

## 后果（Consequences）

### 正面

- **已落地分工**：高频任务本地化，降低云端调用成本与延迟；隐私敏感数据默认本地处理；本地不可用时有明确降级/失败语义；云端 LLM 有主备切换与指标观测；
- **拟议级联的潜在收益**：在保持高置信样本低延迟本地处理的前提下，把 LLM 调用集中到真正困难的样本，有望在相同成本下提升困难语境 F1、降低否定误报，并显著低于“全部调用云端”的成本；
- **可验证**：四路离线对照与 Pareto 表可用数据驱动阈值选择，避免凭经验设定路由比例。

### 负面与风险

1. **置信度未校准导致路由失真**：模型 softmax/概率可能过自信，尤其在小样本合成数据上；未校准的阈值会把错误样本留在本地，反而降低困难语境准确率。必须用独立验证集校准并持续监控人工驳回率；
2. **协议与实现工作量**：需扩展 `model_worker` `/infer` 返回置信度、后端路由控制器、状态记录与指标；当前 worker 响应没有置信度字段，不能直接上线级联；
3. **延迟尾部与依赖**：低置信样本经历“本地推理 + 云端推理”两段延迟，P95 可能高于纯云端或纯本地；需要按业务可接受的 P95 目标筛选 `tau`；
4. **成本波动**：若模型漂移或简历分布变化导致路由比例上升，云成本会非线性增加；需要预算告警、路由比例上限与降级策略；
5. **隐私边界**：路由到云端意味着部分简历内容离开本机；必须确保脱敏覆盖（含匹配链路当前差距的修复）与数据最小化，不能因级联把更多原文送往云端；
6. **评估泄漏与过拟合**：Exp 2 必须使用 Exp 1 冻结的独立 `test` 集；阈值在验证集选、测试集只评估一次；合成数据结论需在真实脱敏数据上复核；
7. **失败语义复杂化**：级联引入更多组合失败（本地失败、路由失败、LLM 失败），需明确每种情况的状态码、审计字段与人工回退路径，避免静默丢失技能或伪造成功。

### 缓解措施

- 先在 `ml/benchmarks/exp2_hybrid_cascade/` 完成离线四路对照与 Pareto 评估，再决定是否推进在线实现；
- 采用影子路由与灰度发布，保留 `SKILL_EXTRACT_BACKEND` 配置开关，默认保持现有单一路径；
- 统一脱敏与证据校验公共函数，所有路由分支强制经过 Pydantic/证据校验与人工核对；
- 设置路由比例与成本告警阈值，超限时回退到保守策略（仅高置信本地或仅人工）。

## 备选方案（Alternatives）

| 方案 | 描述 | 未采用/暂缓原因 |
| --- | --- | --- |
| 全部使用云端 LLM | 技能抽取、召回均走大模型 | 高频调用成本与延迟高；简历正文外发增加隐私风险；技能证据偏移定位与可审计性实现复杂 |
| 全部使用本地小模型 | 匹配分析、面试题也由本地模型生成 | 本地小模型生成与推理能力有限，复杂匹配分析与面试题质量不足；显存/算力要求高 |
| 无置信度固定路由（如按简历长度/岗位类型硬规则） | 用简单规则决定是否调用 LLM | 无法反映模型实际不确定性；易漏掉困难语境或过度调用；缺乏 Pareto 可解释性 |
| 全量级联但不设阈值（所有样本都调用 LLM 精校） | 小模型预标注 + 大模型全部复核 | 成本接近纯云端，失去小模型降本意义 |
| 仅依赖规则词典抽取 | 无模型、纯词表 | 否定/计划误报高，同义与复杂语境召回弱（仅作为 `sys1_dict` 基线） |
| 蒸馏大模型到本地单模型 | 用 LLM 标注数据蒸馏更大本地模型 | 需要高质量标注数据与训练算力，短期成本高；可作为长期路线，与级联互补 |

## 代码索引与验证

| 文件 | 关键符号 |
| --- | --- |
| `backend/app/services/llm.py` | `ChatResult`、`get_client`、`_candidates`、`_create`、`chat`、`chat_with_model` |
| `backend/app/services/skill_service.py` | `fetch_local_worker_items`、`WORKER_ALLOWED_LABELS`、`extract_skills`、`parse_extraction`、`validate_evidence` |
| `backend/app/services/recall_service.py` | `_embed_texts`、`_cosine`、`_tfidf_cosines`、`recall_candidates_for_job` |
| `backend/app/services/match_service.py` | `run_match`、`_parse_json` |
| `backend/app/services/interview_question_service.py` | `generate_interview_questions`、`_build_sanitized_input` |
| `backend/app/core/config.py` | `LLM_API_KEY`、`LLM_BASE_URL`、`LLM_MODEL`、`LLM_TIMEOUT_SECONDS`、`LLM_FALLBACK_MODEL`、`LLM_FALLBACK_BASE_URL`、`SKILL_EXTRACT_BACKEND`、`SKILL_WORKER_URL`、`SKILL_WORKER_TIMEOUT_SECONDS`、`EMBED_WORKER_URL`、`EMBED_WORKER_TIMEOUT_SECONDS`、`RATE_LIMIT_AI_PER_MIN` |
| `backend/app/core/observability.py` | `record_llm_call`、`LLM_REQUESTS_TOTAL`、`LLM_REQUEST_DURATION_SECONDS`、`record_embed_cache`、`record_rate_limit_hit` |
| `backend/app/core/rate_limit.py` | `classify_bucket`（AI 桶：match-analysis / interview-questions / recall / skills-extract） |
| `model_worker/worker.py` | `InferEngine`、`EmbedEngine`、`chunk_text`、`BASE_MODEL`、`MODEL_ID`、`EMBED_MODEL`、`Handler`、`/infer`、`/embed`、`/health` |
| `backend/tests/test_package_b_ai.py` | worker 超时/失败语义、标签过滤、80 项截断、证据校验、匹配提示词约束 |
| `backend/tests/test_llm_fallback.py` | 主备模型切换、错误与超时语义、`model_used` 归属 |
| `backend/tests/test_production_observability_and_redis.py` | LLM 指标记录（成功/fallback/超时/全部失败） |
| 规划：`ml/benchmarks/exp2_hybrid_cascade/` | `sys1_dict` / `sys2_small_lora` / `sys3_llm` / `sys4_cascade` 四路对照与 Pareto 表（提案） |
| `README.md` | 三层 AI 架构与实验局限说明（小样本挑战集 F1 不等同于真实泛化性能） |

## Phase 2/3 实测更新（Exp1 最优本地 LoRA 与 Exp2 级联 Pareto）

- 可复现代码/结果：`ml/benchmarks/exp1_skill_ner/`、`ml/benchmarks/exp2_hybrid_cascade/`、`ml/benchmarks/results/exp1_aggregate/`、`ml/benchmarks/results/exp2_qwen_{0shot,3shot}/`；汇总见 `ml/benchmarks/RESULTS.md`。
- Exp1（`resume_skill_v2`，75 runs，5 seeds）：最优轻量 LoRA 为 `hfl/chinese-macbert-base + LoRA(r=8, qkvo_ffn, seed=42)`，e2e micro F1 **0.9427 ± 0.0197**、neg+plan 误报率 0.0200、可训练参数 1.30%；`macbert/full` 0.9579 ± 0.0091（参数 100%）；生产默认 `rbt3/lora(r=8, qkvo_ffn)` 为 0.8003 ± 0.0014（参数 0.89%，GPU P50 3.01 ms）。
- Exp2 在 Exp1 冻结 test 集（68 文档）上以 `macbert r8 qkvo_ffn seed42` 小模型 + `Qwen/Qwen2.5-7B-Instruct`（hf_local，bfloat16，`do_sample=False`）实测：
  - 0-shot：`sys1_dict` 0.8143、`sys2_small_lora` 0.9487、`sys3_llm` 0.9683；级联 `tau=0.90` e2e micro F1 **0.9956**，仅路由 **45.6%** 文档给 LLM，平均延迟 **205.6 ms**（纯 LLM 批均摊 494.5 ms），估算成本 **$0.2122/1k**（纯 LLM $0.4938/1k）。
  - 3-shot：`sys2_small_lora` 0.9487、`sys3_llm` 0.9867；级联 `tau=0.90` **0.9912**、路由 45.6%、平均延迟 187.7 ms、成本 $0.2530/1k。
  - 延迟口径：LLM 以 `batch_size=8` + left padding 批推理，批吞吐 2.20–2.48 docs/s（均摊单文档 P50 约 412–495 ms）；同实例单独抽取 15 条 `batch_size=1` 实测 P50/P95 为 1.16/2.88 s（0-shot）与 1.11/2.32 s（3-shot）。路由收益来自“高置信本地直出、低置信上云”，而非批处理本身；`tau` 在 0.50–0.95 区间的 Pareto 表见 `results/exp2_qwen_*/exp2_pareto.md`。
- 仍属 Proposed 的部分：`model_worker/worker.py` 的 `/infer` 响应仍未包含逐 span 置信度字段（Exp2 的 `_predict_one_small_torch` 直接读取 softmax 置信度），生产级联落地需按本文 §2 扩展协议与校准；生产默认模型仍为仓库内 `ml/artifacts/lora_rbt3/adapter.pt`（317.8 KB），Exp1/Exp2 结果用于选型与论证，不改默认部署路径。
