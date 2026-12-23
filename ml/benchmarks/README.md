# B 档 ML 基准实验套件 (`ml/benchmarks/`)

本目录包含毕设 B 档的四组可复现实验与远端 GPU 打包/调度工具。所有数据集均由固定
seed 的确定性生成器产出，附带 `MANIFEST.json`（文件 sha256、逐行 sha256、切分与
统计），并内置防泄露/零重叠单元测试。所有实验均提供**纯 Python + numpy 的 CPU
`--smoke` 快速验证模式**；torch / transformers / peft / sentence-transformers /
faiss 全部按需惰性导入，缺失时给出明确报错或按设计降级，不影响本地单测。

> 说明：本地 smoke 模式使用确定性规则/哈希回退（`toy` / `hash` / `mock` 后端，
> 在输出 JSON 中明确标注），仅用于验证数据、指标、流程与聚合逻辑，不代表真实模型
> 效果；真实指标需在 GPU 环境运行完整后端。
>
> **Phase 2/3 真实 GPU 实测结果已落盘**：完整表格（Exp1 多 seed mean±std / Bootstrap CI /
> Paired Bootstrap p-value、Exp2 四路对照与 Pareto、Exp3 五系统与 FAISS 1k–100k 压测、
> Exp4 领域微调前后对比）见 [`RESULTS.md`](RESULTS.md)；原始结果 JSON/Markdown 与轻量
> Exp4 LoRA adapter 位于 [`results/`](results/)（含 `SHA256SUMS.txt`），全部为
> `smoke=false` 的真实模型输出，可在无 GPU 机器直接复核。

---

## 目录结构

```
ml/benchmarks/
├── common.py                     # sha256/确定性 IO/bootstrap/latency/hash embedding 等
├── metrics.py                    # 边界 P/R/F1、语境准确率、端到端 micro/macro F1、误报率
├── pack_gpu_suite.py             # 打包 ml/ -> .tmp/gpu_suite_v2.tar.gz（脱敏+sha256 校验）
├── run_gpu_suite.sh              # 多卡并行调度器（GPUS="0,1,..."）
├── exp1_skill_ner/               # 技能抽取扩容基准 + 多基座/LoRA/多 seed
│   ├── gen_dataset.py            # resume_skill_v2 确定性生成器
│   ├── skill_vocab.py            # 41 个技能及中英别名 + 最长匹配扫描器
│   ├── heuristics.py             # 规则启发式（toy/mock 后端与基线）
│   ├── run_exp1.py               # 训练/评测（full/lora, r=4|8|16, qv|qkvo_ffn）
│   ├── aggregate_exp1.py         # mean±std + 1000 次 bootstrap CI + paired p-value + MD
│   ├── data/                     # 冻结数据 resume_skill_v2.jsonl / MANIFEST.json / 人工抽检样本
│   └── tests/test_exp1_ner.py
├── exp2_hybrid_cascade/          # 大小模型协同四路对照 + Pareto
│   ├── llm_utils.py              # Prompt / 严格 JSON 解析 / 原文 span 回溯校验
│   ├── llm_backend.py            # mock / hf_local (Qwen2.5-7B-Instruct) / openai_compat
│   ├── run_exp2.py               # sys1_dict, sys2_small_lora, sys3_llm, sys4_cascade
│   └── tests/test_exp2_cascade.py
├── exp3_hybrid_recall_faiss/     # 混合召回权重寻优 + FAISS 扩容压测
│   ├── gen_dataset.py            # recall_bench_v2 (40 岗位 × 240 候选人)
│   ├── run_exp3_recall.py        # val 网格搜索 + test 五系统对比 + paired bootstrap
│   ├── bench_faiss_scaling.py    # numpy / FAISS FlatIP / HNSW 1k~100k 压测
│   ├── data/                     # 冻结 jobs/candidates JSONL + MANIFEST.json
│   └── tests/test_exp3_recall.py
├── exp4_bge_domain_ft/           # BGE 招聘领域对比学习微调
│   ├── gen_dataset.py            # bge_train_triplets.jsonl（1080 组，与 Exp3 test 零重叠）
│   ├── train_bge_lora.py         # MNRL/InfoNCE + LoRA（或 full），含 numpy toy 训练
│   ├── eval_bge_comparison.py    # 原始 BGE vs 领域微调 BGE（单向量 & 三路融合）
│   ├── data/                     # 冻结 triplets + MANIFEST.json
│   └── tests/test_exp4_bge.py
└── tests/                        # 公共指标/CLI 测试 + 打包器安全测试
```

---

## 冻结数据集概览

| 数据集 | 规模 | 冻结文件 sha256 (前 12 位) | 关键隔离约束 |
| --- | --- | --- | --- |
| `resume_skill_v2` (Exp1/2) | 254 文档 / 638 提及（train 140/355, dev 46/117, test 68/166）；41 技能；5 类语境；7 种风格 | jsonl `002aa79c3283` | 18 个模板/语义家族按 train(9)/dev(4)/test(5) 严格互斥；无重复文本；gold 与别名扫描器完全一致 |
| `recall_bench_v2` (Exp3/4 eval) | 40 岗位 × 240 候选人（6 方向，0/1/2 分级相关）；val 16 岗位 / test 24 岗位 | jobs `cf5790817cb7`, cands `858e103823f0` | 严格按岗位划分 val/test；难负例 40（同方向缺核心技能）、否定经历干扰 40；同义词/部分匹配/资深初级 |
| `bge_train_triplets` (Exp4) | 1080 组 `(jd_text, pos_resume, hard_neg_resume)`；missing_core_skill 540 / negated_experience 540 | jsonl `447854d8e377` | 与 Exp3 test 集按岗位 ID / 候选人 ID / 模板族 / 文本 **零交集**（生成器与单测双断言） |

### Exp1 语境标签定义

- `explicit_use`：本人明确在生产环境/项目中实际使用；
- `team_other`：团队同事/其他成员负责，非本人职责（如“团队同事负责 K8s，本人负责 FastAPI”）；
- `negation`：未在生产使用 / 仅了解概念 / 只读文档 / 仅课堂练习（含复合条件否定）；
- `learning_plan`：计划学习 / 打算学习 / 正在自学，尚未实际使用；
- `no_skill`：无技能干扰段（应无任何实体）。

风格覆盖：`long_paragraph`（长段落）、`mixed_alias`（中英混排/缩写别名）、
`compound_negation`、`learning_plan`、`team_scope`、`no_skill_distractor`、`standard`。

### 确定性复现

所有生成器使用固定 seed（Exp1 `20261115`、Exp3 `20261116`、Exp4 `20261119`），
排序后遍历、无时间戳、固定 JSON 序列化；`tests` 会重新生成到临时目录并逐字节比对
冻结文件与 `MANIFEST.json` 的 sha256。逐行 sha256 为 JSONL 行字节（不含换行）的
sha256。`human_audit_sample.md` 给出确定性抽取的人工复核样本与复核结论栏。

---

## 本地 CPU Smoke 命令（无需 torch/faiss）

```bash
# 重新生成/校验冻结数据（确定性）
python ml/benchmarks/exp1_skill_ner/gen_dataset.py
python ml/benchmarks/exp3_hybrid_recall_faiss/gen_dataset.py
python ml/benchmarks/exp4_bge_domain_ft/gen_dataset.py

# Exp1：toy 启发式后端，多 seed + 聚合
python ml/benchmarks/exp1_skill_ner/run_exp1.py --smoke --seeds 42,43 \
  --strategies full lora --lora-r 4 --lora-targets qv --out-dir .tmp/exp1_smoke
python ml/benchmarks/exp1_skill_ner/aggregate_exp1.py \
  --runs-dir .tmp/exp1_smoke --out-dir .tmp/exp1_smoke --n-boot 1000

# Exp2：toy 小模型模拟器 + mock LLM，四路对照 + Pareto 扫描
python ml/benchmarks/exp2_hybrid_cascade/run_exp2.py --smoke --out-dir .tmp/exp2_smoke

# Exp3：哈希字符 n-gram 回退向量 + 网格搜索 + 五系统对比
python ml/benchmarks/exp3_hybrid_recall_faiss/run_exp3_recall.py --smoke --out-dir .tmp/exp3_smoke

# Exp3 FAISS 压测（无 faiss 时自动降级为 numpy 基线并给出 warning）
python ml/benchmarks/exp3_hybrid_recall_faiss/bench_faiss_scaling.py --smoke --out-dir .tmp/faiss_smoke

# Exp4：numpy InfoNCE toy adapter 训练 + 对比评测
python ml/benchmarks/exp4_bge_domain_ft/train_bge_lora.py --smoke --out-dir .tmp/exp4_smoke
python ml/benchmarks/exp4_bge_domain_ft/eval_bge_comparison.py --smoke \
  --ft-adapter .tmp/exp4_smoke/toy_adapter.npz --out-dir .tmp/exp4_eval_smoke

# 本地全套 smoke 调度（不访问 GPU）
SMOKE=1 GPUS=0,1 bash ml/benchmarks/run_gpu_suite.sh --out-dir .tmp/suite_smoke

# 单测
python -m pytest ml/benchmarks -q
```

---

## GPU 命令

### 依赖

完整后端需要：`torch`、`transformers`、`peft`、`accelerate`（`faiss-cpu` 用于 FAISS 压测；
BGE 编码器直接用 `transformers` 实现，不再依赖 `sentence-transformers`）；Qwen2.5-7B-Instruct
与 `BAAI/bge-small-zh-v1.5` 权重需提前缓存或允许访问 HuggingFace（离线缓存可用
`HF_HUB_OFFLINE=1`）。所有 `from_pretrained` 在 transformers 5.x 下显式传入
`use_kernels=False`，避免启用 Hub kernels 造成离线失败。未安装 `faiss` 时压测脚本会清晰
降级为 `numpy_linear` 并退出码 0。`--backend torch`/`--backends hf` 在缺依赖时会给出明确
错误提示。脚本调用 `torch.set_num_threads(4)`（可用 `TORCH_NUM_THREADS` 覆盖），避免高核数
CPU 主机在 LoRA 小 batch 上前向过订阅拖慢训练；LoRA 默认学习率 `--lora-lr 1e-3`（full 为
`--lr 5e-5`）。

### Exp1：多基座 + LoRA 消融 + 多 seed

```bash
# full 全量微调（3 基座 × 5 seeds）
python ml/benchmarks/exp1_skill_ner/run_exp1.py \
  --models hfl/rbt3 hfl/chinese-roberta-wwm-ext hfl/chinese-macbert-base \
  --strategies full --seeds 42,43,44,45,46 --out-dir results/exp1_runs

# LoRA：r ∈ {4,8,16}，targets ∈ {qv, qkvo_ffn}
python ml/benchmarks/exp1_skill_ner/run_exp1.py \
  --models hfl/rbt3 hfl/chinese-roberta-wwm-ext hfl/chinese-macbert-base \
  --strategies lora --lora-r 8 --lora-targets qv \
  --seeds 42,43,44,45,46 --out-dir results/exp1_runs

# 聚合：多 seed mean±std、1000 次 Bootstrap 95% CI、Paired Bootstrap p-value + Markdown
python ml/benchmarks/exp1_skill_ner/aggregate_exp1.py \
  --runs-dir results/exp1_runs --out-dir results/exp1_aggregate --n-boot 1000
```

每个 run 输出 `run_<model>_<strategy>_seed<seed>.json`：边界 P/R/F1、端到端
micro/macro F1、语境 accuracy、否定/计划/团队误报率、明确使用召回、可训练参数量与
占比、checkpoint 字节、训练耗时、峰值显存、CPU/GPU 推理 P50/P95 延迟、逐文档
counts（用于 bootstrap）。

指标口径（`metrics.py`）：
- 边界匹配：`(start, end, skill)` 完全相等；
- 语境 accuracy：边界匹配实体上的语境标签一致率；
- 端到端 micro F1：`(doc_id, skill)` 正例（`explicit_use`）对的 micro P/R/F1；
- 端到端 macro F1：按技能宏平均 F1；
- 否定/计划误报率：`negation` + `learning_plan` 金标提及被预测为 `explicit_use` 的比例
  （`negation_fp_rate` 与 `plan_fp_rate` 另分列）；
- 明确使用召回：`explicit_use` 金标提及被边界匹配且预测为 `explicit_use` 的比例。

### Exp2：大小模型协同四路对照 + Pareto

```bash
python ml/benchmarks/exp2_hybrid_cascade/run_exp2.py \
  --small-backend torch --base-model hfl/chinese-macbert-base \
  --adapter-path results/exp1_runs/checkpoints/hfl_chinese_macbert_base_lora_r8_qkvo_ffn_seed42 \
  --llm-backend hf_local --model Qwen/Qwen2.5-7B-Instruct --shot 3 \
  --llm-batch-size 8 --single-latency-docs 15 --max-new-tokens 384 \
  --taus 0.50,0.60,0.70,0.80,0.85,0.90,0.95 \
  --llm-input-price-per-1m 0.50 --llm-output-price-per-1m 1.50 --cost-currency USD \
  --out-dir results/exp2_qwen_3shot
```

- `sys1_dict`：规则词典基线（所有词典命中记为 `explicit_use`）；
- `sys2_small_lora`：Exp1 LoRA 适配器，逐 span softmax 置信度，文档置信度取
  span 置信度最小值（无预测时为 0.99）；
- `sys3_llm`：严格 JSON 解析（允许单个 Markdown code fence；其他格式报错），
  每条 `evidence` 必须逐字出现在原文、`name` 必须可在 evidence 中回溯到别名 span
  （如 `K8s` ↔ `kubernetes`，且 `Java` 不会误匹配 `JavaScript`），非法项计入
  `trace_failures` / `invalid_context` / `parse_errors`；记录 token 数与
  延迟。`--llm-backend` 支持 `hf_local`、`openai_compat`（接口地址与密钥
  仅通过 `--api-base` / 环境变量 `OPENAI_BASE_URL`、`OPENAI_API_KEY` 读取，不写入
  仓库）、`mock`；`hf_local` 默认 `bfloat16` + `do_sample=False` +
  `--max-new-tokens 384`，并启用 `--llm-batch-size 8`（`padding_side='left'` +
  `attention_mask`）批量推理；输出 `systems.sys3_llm.batch_inference`（batch 吞吐
  docs/s、均摊延迟）与单独的 `single_request_latency`（同模型实例上 `batch_size=1`
  确定性抽样 `--single-latency-docs` 条实测 P50/P95），报告中明确区分单请求延迟与
  批吞吐；`--llm-batch-size 1` 可退回逐条推理；
- `sys4_cascade`：文档级置信度路由 `small_conf < tau` 时替换为 LLM 输出，扫描
  `tau ∈ [0.50, 0.60, 0.70, 0.80, 0.85, 0.90, 0.95]`，输出 Pareto 表（F1、否定/
  计划误报率、LLM 路由占比、平均/P95 延迟、按可配置公开 API 单价估算的每千份
  简历成本）。**定价为占位假设，按所选 API 公开价目用参数覆盖。**

输出：`exp2_results.json`、`exp2_summary.md`、`exp2_pareto.md`。

### Exp3：混合召回 + FAISS 扩容

```bash
# val 网格搜索 (w_vec, w_skill, w_tfidf) 步长 0.05 和为 1，test 五系统对比
python ml/benchmarks/exp3_hybrid_recall_faiss/run_exp3_recall.py \
  --embed-backend hf --embed-model BAAI/bge-small-zh-v1.5 \
  --n-boot 1000 --out-dir results/exp3_recall

# FAISS 压测（安装 faiss-cpu 后自动启用 faiss_flat_ip / faiss_hnsw）
python ml/benchmarks/exp3_hybrid_recall_faiss/bench_faiss_scaling.py \
  --sizes 1000,10000,50000,100000 --queries 100 --dim 512 \
  --out-dir results/exp3_faiss
```

- 三路信号：TF-IDF（中英混合 token：英文词 + 中文 char bigram）余弦、结构化技能
  匹配（核心技能覆盖 0.75 + 加分技能覆盖 0.25）、BGE 向量余弦（query 侧使用 BGE
  检索指令前缀）；融合前每个信号按岗位候选集 min-max 归一化；
- 五系统：`tfidf_only`、`skill_only`、`bge_only`、`equal_weight_fusion`、
  `val_optimized_fusion`；输出 Recall@5 / Recall@10 / MRR@10 / NDCG@5 / NDCG@10
  及岗位级 paired bootstrap 95% CI 与双侧符号检验 p-value；
- 相关性口径：Recall/MRR 以 `grade >= 1` 为相关；NDCG 增益 `2^grade - 1`；
  分数并列按候选人 ID 升序稳定排序；
- `bench_faiss_scaling.py`：numpy 精确内积（基线）、`faiss_flat_ip`（精确）、
  `faiss_hnsw`（`M=32`, `efConstruction=200`, `efSearch=256`，可调）；指标含索引
  构建耗时、内存（FAISS 为估算值并标注 `memory_is_estimate=true`）、单查询
  P50/P95/P99 延迟、QPS、Top-10 Recall@10（HNSW vs 精确 FlatIP/numpy 参考）。
  无 `faiss` 时 `warnings` 记录降级，仅运行 `numpy_linear`；
- `--embed-backend auto` 在无 torch/transformers 或 `--smoke` 时回退到确定性
  哈希字符 n-gram 向量（`hash_char_ngram_fallback_v1`），输出中
  `embedding_fallback=true`；`--embed-backend hf` 直接用 `transformers`
  `AutoModel` 的 `[CLS]` 表示（L2 归一化）编码 BGE。

### Exp4：BGE 招聘领域对比学习微调

```bash
# MNRL/InfoNCE + LoRA 微调 BAAI/bge-small-zh-v1.5（--strategy full 可做全量对照）
python ml/benchmarks/exp4_bge_domain_ft/train_bge_lora.py \
  --base-model BAAI/bge-small-zh-v1.5 --strategy lora --lora-r 8 --lora-targets qv \
  --epochs 3 --batch-size 32 --out-dir results/exp4_bge

# 在 Exp3 冻结 test 集上对比 原始 BGE vs 领域微调 BGE（单向量 & 三路融合）
python ml/benchmarks/exp4_bge_domain_ft/eval_bge_comparison.py \
  --orig-backend hf --ft-backend hf --ft-adapter results/exp4_bge/adapter \
  --base-model BAAI/bge-small-zh-v1.5 --n-boot 1000 --out-dir results/exp4_eval
```

- 训练损失：批内正例 + 硬负例候选的 InfoNCE（温度 0.05），BGE 取 `[CLS]` 表示并
  L2 归一化；LoRA 默认作用于 `query`/`value`（`--lora-targets qkvo_ffn` 扩展到
  key/value/output dense/FFN dense）；保存轻量 adapter 与 `train_summary.json`；
- 评测输出 `exp4_eval_results.json` / `exp4_eval_summary.md`，含 Recall@5 /
  Recall@10 / MRR@10 / NDCG@5 / NDCG@10 与 4 组配对比较的 delta、95% CI 与
  p-value；三路融合默认权重 `0.34, 0.33, 0.33`（可通过 `--fusion-weights` 指定）；
- CPU smoke 使用 `hash_char_ngram_fallback_v1` 原始向量 + numpy InfoNCE toy
  adapter（64 维线性投影）跑通全流程，指标不具科学意义，仅验证流程正确性。

### 远端 GPU 打包与多卡并发调度

```bash
# 1) 打包 ml/ -> .tmp/gpu_suite_v2.tar.gz（默认输出在仓库外/被忽略目录）
python ml/benchmarks/pack_gpu_suite.py --max-file-mb 5
# 校验已有归档
python ml/benchmarks/pack_gpu_suite.py --verify .tmp/gpu_suite_v2.tar.gz

# 2) 上传归档与 sha256 到 GPU 机器后，多卡并行：
GPUS="0,1,2,3" bash ml/benchmarks/run_gpu_suite.sh --out-dir results_bundle
# 自定义调度：
bash ml/benchmarks/run_gpu_suite.sh --gpus 0,1 --out-dir results_bundle --dry-run
```

`pack_gpu_suite.py` 特性：
- 确定性 tar.gz（固定 mtime/uid/gid/排序、gzip `mtime=0`），同一内容重复打包
  sha256 一致；归档内附 `MANIFEST.sha256`（逐文件 sha256）与
  `gpu_suite_manifest.json`，同目录生成 `.sha256` 伴随文件；
- 跳过 `__pycache__`/`.pytest_cache`/`*.pyc`、所有隐藏文件与 `.env*`、私钥/凭据
  文件（`*.pem`/`*.key`/`id_rsa*`/`credentials*` 等）、大于 `--max-file-mb`
  （默认 5 MB，如全量 checkpoint）的文件；跳过明细写入返回/manifest；
- **拒绝**含敏感模式的文件（默认报错退出；`--skip-forbidden` 可改为跳过）：本机
  用户目录绝对路径、私钥块、API token 前缀、`password/api_key/secret = "..."` 赋值、
  内部域名/内网跳板机关键词、裸 IP URL、非公共包索引等；打包后会重新打开归档复检路径
  安全性、逐文件 sha256 与敏感内容；错误信息只给出文件名与模式标签，不回显内容。

`run_gpu_suite.sh` 特性：
- 未指定 `GPUS` 时通过 `nvidia-smi` 仅选择 `memory.used < 500 MiB` 的实时空闲 GPU，
  最多取前 4 张（`head -n 4`，并发上限 4 卡），无 GPU/无 `nvidia-smi` 时回退为 `0`；
- 任务按 GPU 槽位轮转排队并行执行（每个任务 `CUDA_VISIBLE_DEVICES=<gpu>` 单卡），
  支持环境变量 `PYTHON_BIN`、`RESULTS_DIR`、`EXP1_MODELS`、`EXP1_STRATEGIES`、
  `EXP1_LORA_CONFIGS`（如 `"4:qv 8:qv 16:qv 8:qkvo_ffn"`）、`EXP1_SEEDS`、
  `EXP2_MODEL`、`EXP2_SHOTS`、`EXP2_BASE_MODEL`（默认 `hfl/chinese-macbert-base`）、
  `EXP2_SMALL_ADAPTER`（默认 Exp1 最优 LoRA `hfl_chinese_macbert_base_lora_r8_qkvo_ffn_seed42`）、
  `EXP4_BASE_MODEL`、`FAISS_SIZES`、`FAISS_QUERIES`、`EXP1_NBOOT`；
- 任务集合：Exp1 各模型 × 策略 × LoRA 配置 × seed；Exp2 Qwen2.5-7B 各 shot 设置
  （等待 Exp1 最优 macbert LoRA adapter 就绪，超时 `EXP2_ADAPTER_WAIT_S`）；Exp3 召回 +
  FAISS 压测；Exp4 训练后串行评测；全部完成后自动运行 `aggregate_exp1.py` 并生成
  `results_bundle/SUMMARY.md`（失败任务记录在 `logs/failed_jobs.txt`，存在失败时
  退出码非 0）；
- `--dry-run` 仅打印 GPU 分配与命令；`SMOKE=1` 可用 CPU smoke 命令跑通完整调度流程。

结果包结构（`results_bundle/`）：

```
results_bundle/
├── SUMMARY.md
├── logs/                       # scheduler.log + 每个任务日志 + failed_jobs.txt
├── exp1_runs/                  # 每个 run 的 JSON
├── exp1_aggregate/             # exp1_aggregate.json + exp1_summary.md
├── exp2_qwen_0shot/            # exp2_results.json + exp2_summary.md + exp2_pareto.md
├── exp2_qwen_3shot/
├── exp3_recall/                # exp3_results.json + exp3_summary.md
├── exp3_faiss/                 # faiss_scaling_results.json + faiss_scaling_summary.md
├── exp4_bge/                   # adapter/ + train_summary.json
└── exp4_eval/                  # exp4_eval_results.json + exp4_eval_summary.md
```

---

## 测试覆盖（`python -m pytest ml/benchmarks -q`）

- 确定性：Exp1/Exp3/Exp4 重新生成到临时目录，逐字节对比冻结文件与 manifest sha256；
- 防泄露：Exp1 train/dev/test 家族与语义主题互斥、无重复文本；Exp3 val/test 按岗位
  严格隔离；Exp4 与 Exp3 test 集岗位 ID / 候选人 ID / 模板族 / 文本零交集；
- 指标正确性：手算 P/R/F1、NDCG、MRR、Recall@K、语境误报/召回与 bootstrap；
- CPU smoke 端到端：Exp1 run+aggregate、Exp2 解析/回溯/级联路由/Pareto、Exp3 召回
  与 FAISS numpy/无 faiss 降级（含 stub faiss 覆盖 FlatIP/HNSW 代码路径）、Exp4 训练
  与对比评测、`run_gpu_suite.sh` 语法与 dry-run；
- 打包器安全：确定性 sha256、敏感内容拒绝/跳过、凭据/大文件过滤、归档校验与
  仓库内禁用字符串扫描。

---

## 注意事项与已知边界

- 所有 `--smoke` 结果由规则/哈希/mock 后端产生，不应直接写入论文结论；论文数字应
  来自 GPU 环境完整后端运行产物。
- `bench_faiss_scaling.py` 在无 `faiss` 时只输出 numpy 基线并标记 `faiss_available=false`；
  FAISS 内存为估算值；HNSW 召回率取决于 `M`/`efConstruction`/`efSearch`。
- Exp2 的 LLM 价格默认值仅为可配置占位（USD/百万 tokens），请按实际调用 API 的公开
  价目通过参数覆盖；`openai_compat` 的地址和密钥仅从环境变量读取，不落盘。
- Exp1 `full` 模式 checkpoint 为参数量估算/权重字节统计；`--save-ckpts` 才落盘全量
  权重，且全量权重不应提交或打入 GPU 压缩包（>5MB 会被打包器跳过）。
- BGE / Qwen 等模型受各自许可证约束，仓库不包含任何外部模型权重。
- `.tmp/` 为本地运行产物目录（默认输出位置）；请确保其处于 `.gitignore` 中。
