# Exp4 原始 BGE vs 领域微调 BGE 对比评测

- 评测集: Exp3 冻结 `test` 集 (24 jobs, 240 candidates)
- original embedder: `hf_bge:BAAI/bge-small-zh-v1.5` (backend=hf)
- fine-tuned embedder: `hf_bge_lora:BAAI/bge-small-zh-v1.5` (backend=hf, adapter=ml/benchmarks/results/exp4_bge/adapter)
- 三路融合权重 (w_vec, w_skill, w_tfidf): (0.34, 0.33, 0.33); bootstrap=1000 resamples over test jobs
- embedding fallback: orig=False, ft=False

## 1. 系统指标 (mean [95% bootstrap CI])

| system | recall@5 | recall@10 | mrr@10 | ndcg@5 | ndcg@10 |
| --- | --- | --- | --- | --- | --- |
| orig_bge_only | 0.1305 [0.1098, 0.1507] | 0.2380 [0.2090, 0.2655] | 0.9146 [0.8083, 1.0000] | 0.4608 [0.3683, 0.5577] | 0.5213 [0.4314, 0.6126] |
| ft_bge_only | 0.1200 [0.1004, 0.1389] | 0.2408 [0.2051, 0.2782] | 0.8694 [0.7528, 0.9722] | 0.4620 [0.3581, 0.5664] | 0.5313 [0.4260, 0.6389] |
| orig_bge_fusion | 0.1949 [0.1716, 0.2227] | 0.3818 [0.3401, 0.4297] | 1.0000 [1.0000, 1.0000] | 0.9329 [0.8927, 0.9672] | 0.9551 [0.9274, 0.9785] |
| ft_bge_fusion | 0.1949 [0.1718, 0.2235] | 0.3818 [0.3415, 0.4307] | 1.0000 [1.0000, 1.0000] | 0.9334 [0.8916, 0.9680] | 0.9554 [0.9263, 0.9797] |

## 2. Paired Bootstrap 显著性 (delta = FT - orig)

| comparison | metric | delta [95% CI] | p-value | sig (p<0.05) |
| --- | --- | --- | --- | --- |
| FT single vs orig single | recall@5 | -0.0106 [-0.0260, +0.0083] | 0.2200 | no |
| FT single vs orig single | recall@10 | +0.0027 [-0.0088, +0.0143] | 0.6060 | no |
| FT single vs orig single | mrr@10 | -0.0451 [-0.1472, +0.0458] | 0.3520 | no |
| FT single vs orig single | ndcg@5 | +0.0012 [-0.0527, +0.0639] | 0.9800 | no |
| FT single vs orig single | ndcg@10 | +0.0100 [-0.0285, +0.0433] | 0.5740 | no |
| FT fusion vs orig fusion | recall@5 | +0.0000 [+0.0000, +0.0000] | 1.0000 | no |
| FT fusion vs orig fusion | recall@10 | +0.0000 [+0.0000, +0.0000] | 1.0000 | no |
| FT fusion vs orig fusion | mrr@10 | +0.0000 [+0.0000, +0.0000] | 1.0000 | no |
| FT fusion vs orig fusion | ndcg@5 | +0.0005 [+0.0000, +0.0015] | 0.7520 | no |
| FT fusion vs orig fusion | ndcg@10 | +0.0003 [-0.0009, +0.0017] | 0.7420 | no |
| FT single vs orig fusion | recall@5 | -0.0749 [-0.1077, -0.0460] | 0.0000 | yes |
| FT single vs orig fusion | recall@10 | -0.1410 [-0.1953, -0.0918] | 0.0000 | yes |
| FT single vs orig fusion | mrr@10 | -0.1306 [-0.2514, -0.0278] | 0.0140 | yes |
| FT single vs orig fusion | ndcg@5 | -0.4709 [-0.5802, -0.3595] | 0.0000 | yes |
| FT single vs orig fusion | ndcg@10 | -0.4238 [-0.5306, -0.3183] | 0.0000 | yes |
| FT fusion vs orig single | recall@5 | +0.0644 [+0.0396, +0.0930] | 0.0000 | yes |
| FT fusion vs orig single | recall@10 | +0.1438 [+0.0999, +0.1954] | 0.0000 | yes |
| FT fusion vs orig single | mrr@10 | +0.0854 [+0.0000, +0.1876] | 0.0680 | no |
| FT fusion vs orig single | ndcg@5 | +0.4727 [+0.3744, +0.5692] | 0.0000 | yes |
| FT fusion vs orig single | ndcg@10 | +0.4341 [+0.3470, +0.5260] | 0.0000 | yes |

说明：单向量路仅使用 BGE 余弦相似度（按岗位候选集 min-max 归一化）；融合路使用 `w_vec * norm(BGE) + w_skill * norm(skill) + w_tfidf * norm(tfidf)`。Recall/MRR 以 grade>=1 为相关，NDCG 增益 = 2^grade - 1；p 值为基于 test 岗位配对 bootstrap 的双侧符号检验。
