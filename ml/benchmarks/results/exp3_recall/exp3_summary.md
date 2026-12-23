# Exp3 混合召回权重寻优与系统对比

- dataset: `recall_bench_v2`; val jobs: 16; test jobs: 24; candidates: 240
- embedding backend: `hf` -> `transformers:BAAI/bge-small-zh-v1.5` (fallback=False)
- grid: step=0.05, combinations=231, best weights (w_vec, w_skill, w_tfidf) = (0.00, 1.00, 0.00)
- bootstrap: 1000 resamples over jobs, seed=20261117
- 融合前每个信号按岗位候选集做 min-max 归一化；相关性: Recall/MRR 以 grade>=1 为相关，NDCG 增益 = 2^grade - 1。

## 1. Val 网格搜索最优权重与 Val 指标

| system | Recall@5 | Recall@10 | MRR@10 | NDCG@5 | NDCG@10 |
| --- | --- | --- | --- | --- | --- |
| tfidf_only | 0.1699 | 0.3358 | 1.0000 | 0.6755 | 0.7474 |
| skill_only | 0.1878 | 0.3756 | 1.0000 | 0.9438 | 0.9766 |
| bge_only | 0.1210 | 0.2233 | 1.0000 | 0.4118 | 0.5062 |
| equal_weight_fusion | 0.1878 | 0.3756 | 1.0000 | 0.9209 | 0.9476 |
| val_optimized_fusion | 0.1878 | 0.3756 | 1.0000 | 0.9438 | 0.9766 |

## 2. Test 集五系统对比 (mean [95% bootstrap CI])

| system | recall@5 | recall@10 | mrr@10 | ndcg@5 | ndcg@10 |
| --- | --- | --- | --- | --- | --- |
| tfidf_only | 0.1769 [0.1613, 0.1949] | 0.3339 [0.3059, 0.3669] | 0.9792 [0.9375, 1.0000] | 0.7192 [0.6605, 0.7729] | 0.7976 [0.7573, 0.8325] |
| skill_only | 0.1933 [0.1695, 0.2215] | 0.3872 [0.3387, 0.4445] | 1.0000 [1.0000, 1.0000] | 0.9524 [0.9293, 0.9746] | 0.9660 [0.9486, 0.9815] |
| bge_only | 0.1305 [0.1108, 0.1503] | 0.2380 [0.2080, 0.2652] | 0.9146 [0.8187, 1.0000] | 0.4608 [0.3774, 0.5479] | 0.5213 [0.4389, 0.6048] |
| equal_weight_fusion | 0.1949 [0.1715, 0.2195] | 0.3818 [0.3390, 0.4251] | 1.0000 [1.0000, 1.0000] | 0.9329 [0.8941, 0.9672] | 0.9551 [0.9294, 0.9789] |
| val_optimized_fusion | 0.1933 [0.1701, 0.2212] | 0.3872 [0.3415, 0.4435] | 1.0000 [1.0000, 1.0000] | 0.9524 [0.9268, 0.9748] | 0.9660 [0.9472, 0.9827] |

## 3. Test 集 Paired Bootstrap 显著性 (delta = A - B)

| A | B | metric | delta [95% CI] | p-value | sig (p<0.05) |
| --- | --- | --- | --- | --- | --- |
| tfidf_only | skill_only | recall@5 | -0.0165 [-0.0419, +0.0000] | 0.0820 | no |
| tfidf_only | skill_only | recall@10 | -0.0533 [-0.0856, -0.0265] | 0.0000 | yes |
| tfidf_only | skill_only | mrr@10 | -0.0208 [-0.0625, +0.0000] | 0.6980 | no |
| tfidf_only | skill_only | ndcg@5 | -0.2333 [-0.3035, -0.1705] | 0.0000 | yes |
| tfidf_only | skill_only | ndcg@10 | -0.1684 [-0.2152, -0.1230] | 0.0000 | yes |
| tfidf_only | bge_only | recall@5 | +0.0463 [+0.0259, +0.0704] | 0.0000 | yes |
| tfidf_only | bge_only | recall@10 | +0.0959 [+0.0562, +0.1359] | 0.0000 | yes |
| tfidf_only | bge_only | mrr@10 | +0.0646 [-0.0312, +0.1708] | 0.2440 | no |
| tfidf_only | bge_only | ndcg@5 | +0.2584 [+0.1645, +0.3599] | 0.0000 | yes |
| tfidf_only | bge_only | ndcg@10 | +0.2763 [+0.1903, +0.3600] | 0.0000 | yes |
| tfidf_only | equal_weight_fusion | recall@5 | -0.0180 [-0.0417, -0.0015] | 0.0180 | yes |
| tfidf_only | equal_weight_fusion | recall@10 | -0.0479 [-0.0735, -0.0270] | 0.0000 | yes |
| tfidf_only | equal_weight_fusion | mrr@10 | -0.0208 [-0.0625, +0.0000] | 0.6380 | no |
| tfidf_only | equal_weight_fusion | ndcg@5 | -0.2138 [-0.2718, -0.1534] | 0.0000 | yes |
| tfidf_only | equal_weight_fusion | ndcg@10 | -0.1575 [-0.1941, -0.1184] | 0.0000 | yes |
| tfidf_only | val_optimized_fusion | recall@5 | -0.0165 [-0.0419, +0.0000] | 0.0860 | no |
| tfidf_only | val_optimized_fusion | recall@10 | -0.0533 [-0.0871, -0.0256] | 0.0000 | yes |
| tfidf_only | val_optimized_fusion | mrr@10 | -0.0208 [-0.0625, +0.0000] | 0.7420 | no |
| tfidf_only | val_optimized_fusion | ndcg@5 | -0.2333 [-0.3006, -0.1585] | 0.0000 | yes |
| tfidf_only | val_optimized_fusion | ndcg@10 | -0.1684 [-0.2129, -0.1206] | 0.0000 | yes |
| skill_only | bge_only | recall@5 | +0.0628 [+0.0344, +0.0913] | 0.0000 | yes |
| skill_only | bge_only | recall@10 | +0.1492 [+0.0962, +0.2082] | 0.0000 | yes |
| skill_only | bge_only | mrr@10 | +0.0854 [+0.0000, +0.1876] | 0.0860 | no |
| skill_only | bge_only | ndcg@5 | +0.4917 [+0.3945, +0.5875] | 0.0000 | yes |
| skill_only | bge_only | ndcg@10 | +0.4447 [+0.3507, +0.5393] | 0.0000 | yes |
| skill_only | equal_weight_fusion | recall@5 | -0.0015 [-0.0046, +0.0000] | 0.7560 | no |
| skill_only | equal_weight_fusion | recall@10 | +0.0054 [-0.0031, +0.0153] | 0.2780 | no |
| skill_only | equal_weight_fusion | mrr@10 | +0.0000 [+0.0000, +0.0000] | 1.0000 | no |
| skill_only | equal_weight_fusion | ndcg@5 | +0.0195 [-0.0057, +0.0493] | 0.1660 | no |
| skill_only | equal_weight_fusion | ndcg@10 | +0.0109 [-0.0093, +0.0343] | 0.3420 | no |
| skill_only | val_optimized_fusion | recall@5 | +0.0000 [+0.0000, +0.0000] | 1.0000 | no |
| skill_only | val_optimized_fusion | recall@10 | +0.0000 [+0.0000, +0.0000] | 1.0000 | no |
| skill_only | val_optimized_fusion | mrr@10 | +0.0000 [+0.0000, +0.0000] | 1.0000 | no |
| skill_only | val_optimized_fusion | ndcg@5 | +0.0000 [+0.0000, +0.0000] | 1.0000 | no |
| skill_only | val_optimized_fusion | ndcg@10 | +0.0000 [+0.0000, +0.0000] | 1.0000 | no |
| bge_only | equal_weight_fusion | recall@5 | -0.0644 [-0.0907, -0.0384] | 0.0000 | yes |
| bge_only | equal_weight_fusion | recall@10 | -0.1438 [-0.1901, -0.1007] | 0.0000 | yes |
| bge_only | equal_weight_fusion | mrr@10 | -0.0854 [-0.1833, +0.0000] | 0.0560 | no |
| bge_only | equal_weight_fusion | ndcg@5 | -0.4722 [-0.5668, -0.3727] | 0.0000 | yes |
| bge_only | equal_weight_fusion | ndcg@10 | -0.4338 [-0.5232, -0.3458] | 0.0000 | yes |
| bge_only | val_optimized_fusion | recall@5 | -0.0628 [-0.0916, -0.0367] | 0.0000 | yes |
| bge_only | val_optimized_fusion | recall@10 | -0.1492 [-0.2039, -0.0969] | 0.0000 | yes |
| bge_only | val_optimized_fusion | mrr@10 | -0.0854 [-0.1917, +0.0000] | 0.0780 | no |
| bge_only | val_optimized_fusion | ndcg@5 | -0.4917 [-0.5801, -0.4027] | 0.0000 | yes |
| bge_only | val_optimized_fusion | ndcg@10 | -0.4447 [-0.5304, -0.3605] | 0.0000 | yes |
| equal_weight_fusion | val_optimized_fusion | recall@5 | +0.0015 [+0.0000, +0.0046] | 0.7360 | no |
| equal_weight_fusion | val_optimized_fusion | recall@10 | -0.0054 [-0.0148, +0.0030] | 0.2500 | no |
| equal_weight_fusion | val_optimized_fusion | mrr@10 | +0.0000 [+0.0000, +0.0000] | 1.0000 | no |
| equal_weight_fusion | val_optimized_fusion | ndcg@5 | -0.0195 [-0.0516, +0.0112] | 0.1720 | no |
| equal_weight_fusion | val_optimized_fusion | ndcg@10 | -0.0109 [-0.0362, +0.0120] | 0.3620 | no |
