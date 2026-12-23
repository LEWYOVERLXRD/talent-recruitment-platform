# Exp2 大小模型协同级联实验结果

- dataset: `resume_skill_v2` (sha256 `002aa79c32838713...`), test docs: 68
- small model: backend=`torch`, base=`hfl/chinese-macbert-base`, adapter=`ml/benchmarks/results/exp1_runs/checkpoints/hfl_chinese_macbert_base_lora_r8_qkvo_ffn_seed42`
- LLM: backend=`hf_local`, model=`Qwen/Qwen2.5-7B-Instruct`, shot=0
- 定价假设（每百万 tokens，USD，可由参数覆盖）: input=0.5, output=1.5

## 1. 四路系统总体对比

| system | e2e micro F1 | boundary F1 | context acc | neg+plan FP | explicit recall | P50/P95 latency (ms) | cost / 1k resumes |
| --- | --- | --- | --- | --- | --- | --- | --- |
| sys1_dict | 0.8143 | 1.0000 | 0.6867 | 1.0000 | 1.0000 | 0.027 / 0.040 | 0.0000 |
| sys2_small_lora | 0.9487 | 0.8636 | 0.9013 | 0.0000 | 0.9737 | 9.556 / 12.016 | 0.0000 |
| sys3_llm | 0.9683 | 0.9816 | 0.9938 | 0.0000 | 0.9386 | 494.469 / 739.205 | 0.4938 |

- LLM 输出校验统计: {"raw_items": 162, "valid_spans": 160, "trace_failures": 2, "invalid_context": 0, "duplicates": 0, "parse_errors": 10, "docs": 68}
- LLM token 统计: {"prompt_tokens_total": 24035, "completion_tokens_total": 14372, "avg_prompt_tokens_per_doc": 353.45588235294116, "avg_completion_tokens_per_doc": 211.35294117647058}

## 2. Cascade Pareto 曲线 (置信度阈值扫描)

| tau | LLM 路由占比 % | e2e micro F1 | boundary F1 | neg+plan FP | team FP | explicit recall | avg latency (ms) | P95 latency (ms) | cost / 1k resumes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0.50 | 35.3% (24/68) | 0.9658 | 0.9940 | 0.0000 | 0.5000 | 0.9912 | 162.890 | 520.174 | 0.1642 |
| 0.60 | 35.3% (24/68) | 0.9658 | 0.9940 | 0.0000 | 0.5000 | 0.9912 | 162.890 | 520.174 | 0.1642 |
| 0.70 | 36.8% (25/68) | 0.9700 | 0.9940 | 0.0000 | 0.4167 | 0.9912 | 171.252 | 557.697 | 0.1730 |
| 0.80 | 41.2% (28/68) | 0.9826 | 0.9940 | 0.0000 | 0.1667 | 0.9912 | 185.569 | 577.946 | 0.1899 |
| 0.85 | 42.6% (29/68) | 0.9869 | 0.9940 | 0.0000 | 0.0833 | 0.9912 | 191.453 | 577.946 | 0.1967 |
| 0.90 | 45.6% (31/68) | 0.9956 | 1.0000 | 0.0000 | 0.0833 | 1.0000 | 205.621 | 577.946 | 0.2122 |
| 0.95 | 51.5% (35/68) | 0.9912 | 0.9970 | 0.0000 | 0.0833 | 0.9912 | 233.257 | 577.946 | 0.2436 |

- 批推理配置: batch_size=8, batches=9, throughput=2.201 docs/s, amortized per-doc P50/P95=494.5/739.2 ms
- 单请求延迟 (batch_size=1, 抽样 15 条实测): P50/P95=1157.0/2878.0 ms

说明：路由规则为文档级 `small_conf < tau` 时路由给 LLM，其中 `small_conf` 取小模型所有预测 span 置信度的最小值（无预测时为 0.99）。四路对比表中 sys3_llm 的延迟为批推理均摊延迟（batch_size 见上），单请求延迟另列；级联延迟 = 小模型实测耗时 + 被路由时 LLM 均摊耗时；成本按实测 token 数与配置单价估算。
