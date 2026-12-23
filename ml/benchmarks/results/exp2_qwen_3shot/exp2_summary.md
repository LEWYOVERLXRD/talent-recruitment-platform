# Exp2 大小模型协同级联实验结果

- dataset: `resume_skill_v2` (sha256 `002aa79c32838713...`), test docs: 68
- small model: backend=`torch`, base=`hfl/chinese-macbert-base`, adapter=`ml/benchmarks/results/exp1_runs/checkpoints/hfl_chinese_macbert_base_lora_r8_qkvo_ffn_seed42`
- LLM: backend=`hf_local`, model=`Qwen/Qwen2.5-7B-Instruct`, shot=3
- 定价假设（每百万 tokens，USD，可由参数覆盖）: input=0.5, output=1.5

## 1. 四路系统总体对比

| system | e2e micro F1 | boundary F1 | context acc | neg+plan FP | explicit recall | P50/P95 latency (ms) | cost / 1k resumes |
| --- | --- | --- | --- | --- | --- | --- | --- |
| sys1_dict | 0.8143 | 1.0000 | 0.6867 | 1.0000 | 1.0000 | 0.026 / 0.041 | 0.0000 |
| sys2_small_lora | 0.9487 | 0.8636 | 0.9013 | 0.0000 | 0.9737 | 9.874 / 10.726 | 0.0000 |
| sys3_llm | 0.9867 | 0.9847 | 1.0000 | 0.0000 | 0.9737 | 411.618 / 585.365 | 0.5769 |

- LLM 输出校验统计: {"raw_items": 164, "valid_spans": 161, "trace_failures": 3, "invalid_context": 0, "duplicates": 0, "parse_errors": 1, "docs": 68}
- LLM token 统计: {"prompt_tokens_total": 44639, "completion_tokens_total": 11272, "avg_prompt_tokens_per_doc": 656.4558823529412, "avg_completion_tokens_per_doc": 165.76470588235293}

## 2. Cascade Pareto 曲线 (置信度阈值扫描)

| tau | LLM 路由占比 % | e2e micro F1 | boundary F1 | neg+plan FP | team FP | explicit recall | avg latency (ms) | P95 latency (ms) | cost / 1k resumes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0.50 | 35.3% (24/68) | 0.9614 | 0.9848 | 0.0000 | 0.5000 | 0.9825 | 148.304 | 455.644 | 0.1951 |
| 0.60 | 35.3% (24/68) | 0.9614 | 0.9848 | 0.0000 | 0.5000 | 0.9825 | 148.304 | 455.644 | 0.1951 |
| 0.70 | 36.8% (25/68) | 0.9655 | 0.9848 | 0.0000 | 0.4167 | 0.9825 | 155.012 | 462.166 | 0.2043 |
| 0.80 | 41.2% (28/68) | 0.9782 | 0.9848 | 0.0000 | 0.1667 | 0.9825 | 169.677 | 465.690 | 0.2269 |
| 0.85 | 42.6% (29/68) | 0.9825 | 0.9848 | 0.0000 | 0.0833 | 0.9825 | 175.522 | 465.690 | 0.2354 |
| 0.90 | 45.6% (31/68) | 0.9912 | 0.9909 | 0.0000 | 0.0833 | 0.9912 | 187.684 | 465.690 | 0.2530 |
| 0.95 | 51.5% (35/68) | 0.9868 | 0.9878 | 0.0000 | 0.0833 | 0.9825 | 212.059 | 465.690 | 0.2888 |

- 批推理配置: batch_size=8, batches=9, throughput=2.475 docs/s, amortized per-doc P50/P95=411.6/585.4 ms
- 单请求延迟 (batch_size=1, 抽样 15 条实测): P50/P95=1114.9/2319.9 ms

说明：路由规则为文档级 `small_conf < tau` 时路由给 LLM，其中 `small_conf` 取小模型所有预测 span 置信度的最小值（无预测时为 0.99）。四路对比表中 sys3_llm 的延迟为批推理均摊延迟（batch_size 见上），单请求延迟另列；级联延迟 = 小模型实测耗时 + 被路由时 LLM 均摊耗时；成本按实测 token 数与配置单价估算。
