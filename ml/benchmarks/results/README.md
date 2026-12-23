# Phase 2/3 GPU 实验结果目录

本目录保存一次真实 GPU 全量运行的结果归档（`smoke=false`，无 mock/toy/hash 回退）：

- 运行环境：4 × NVIDIA H20-3e（CUDA），Python 3.12，torch 2.9.0+cu128，transformers 5.27.1，
  peft 0.22.0，faiss-cpu 1.16.1；模型离线本地加载。
- 归档校验：上传/回传时压缩包 sha256 为
  `71cfd0ec518fb2cce49d642d3f88801c1f7cabd4cd0fc302750ea45addfdaed2`；解包后逐文件校验见
  `SHA256SUMS.txt`（在仓库根目录执行 `cd ml/benchmarks/results && sha256sum -c SHA256SUMS.txt`）。
- 目录内容：
  - `exp1_runs/`：75 个 Exp1 run JSON（3 基座 ×（full 5 seeds + lora 4 配置 × 5 seeds））；
  - `exp1_aggregate/`：多 seed 聚合、1000 次 Bootstrap 95% CI、Paired Bootstrap p-value；
  - `exp2_qwen_0shot/`、`exp2_qwen_3shot/`：四路对照与级联 Pareto（含 batch 吞吐与 bs=1 单请求延迟）；
  - `exp3_recall/`：val 网格寻优 + test 五系统对比 + paired bootstrap；
  - `exp3_faiss/`：numpy/FlatIP/HNSW 1k–100k 压测；
  - `exp4_bge/`：训练摘要 + 轻量 LoRA adapter（259 KB，配 `adapter/SHA256SUMS.txt`）；
  - `exp4_eval/`：原始 BGE vs 领域微调 BGE 对比（单向量 & 三路融合）；
  - `logs/`：调度摘要与失败列表（`failed_jobs.txt` 为空 = 0 失败）。
- 说明：归档中未包含 Exp1 的 60 个 LoRA adapter（单份约 0.3–5.4 MB）与 full checkpoint；它们可由
  `ml/benchmarks/RESULTS.md` 中的命令复现。完整表格与结论见 `ml/benchmarks/RESULTS.md`。
