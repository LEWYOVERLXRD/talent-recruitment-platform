# B 档四大 GPU 实验实测结果（Phase 2/3）

> 本文件中的全部数字均来自仓库内 `ml/benchmarks/results/` 的 JSON 实测输出，
> 由 `ml/benchmarks/` 中的可复现代码在真实 GPU 环境运行得到（`smoke=false`、无 mock/toy/hash 回退），
> 未使用任何占位或手填数字。数据集与评测协议见 `ml/benchmarks/README.md` 与各 `data/MANIFEST.json`。

## 运行环境与口径

- 硬件：4 × NVIDIA H20-3e（CUDA），并发调度前仅选用 `memory.used < 500 MiB` 的空闲卡，最多 4 卡同时运行；矩阵/向量检索延迟另含 CPU 实测路径。
- 软件：Python 3.12 虚拟环境（复用系统 torch 2.9.0+cu128）、transformers 5.27.1、peft 0.22.0、faiss-cpu 1.16.1；5 个开源基座模型全部离线本地加载（`use_kernels=False`，无联网）。
- 调度：`ml/benchmarks/run_gpu_suite.sh` 共 80 个任务（75 个 Exp1 run + Exp2 0/3-shot + Exp3 召回/FAISS + Exp4 训练/评测），`failed_jobs.txt` 为空（0 失败）。
- 固定超参：Exp1 full `lr=5e-5`、LoRA `lora_lr=1e-3`、`lora_alpha=2r`、3 epochs、batch 16；`torch.set_num_threads(4)` 抑制高核数主机 CPU 线程过订阅。
- 数据冻结：`resume_skill_v2` sha256 `002aa79c32838713…`（254 文档 / 638 提及；test 68 文档 / 166 提及）；`recall_bench_v2` 40 岗位 × 240 候选人（val 16 / test 24 岗位）；`bge_train_triplets` 1080 组（sha256 `447854d8e377…`，与 Exp3 test 零交集）。

---

## Exp 1：技能抽取扩容基准（3 基座 × full/LoRA × 5 seeds）

### 1.1 多 Seed 指标（mean ± std，5 seeds: 42–46）

## 1. 多 Seed 指标 (mean ± std)

| config | seeds | boundary P | boundary R | boundary F1 | e2e micro F1 | e2e macro F1 | context acc | neg FP | plan FP | neg+plan FP | explicit recall |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| hfl/chinese-macbert-base / full | 5 | 0.8387 ± 0.0558 | 0.9253 ± 0.0274 | 0.8796 ± 0.0430 | 0.9579 ± 0.0091 | 0.8525 ± 0.0398 | 0.9580 ± 0.0243 | 0.0000 ± 0.0000 | 0.0000 ± 0.0000 | 0.0000 ± 0.0000 | 0.9947 ± 0.0043 |
| hfl/chinese-macbert-base / lora (r=16, qv) | 5 | 0.8877 ± 0.0448 | 0.9590 ± 0.0220 | 0.9218 ± 0.0340 | 0.7813 ± 0.0075 | 0.6285 ± 0.0601 | 0.7114 ± 0.0158 | 0.9100 ± 0.0490 | 0.7900 ± 0.1319 | 0.8500 ± 0.0880 | 0.9930 ± 0.0035 |
| hfl/chinese-macbert-base / lora (r=4, qv) | 5 | 0.8659 ± 0.0136 | 0.8771 ± 0.0124 | 0.8713 ± 0.0075 | 0.7440 ± 0.0245 | 0.5201 ± 0.0199 | 0.7209 ± 0.0213 | 0.7400 ± 0.1114 | 0.8100 ± 0.0490 | 0.7750 ± 0.0758 | 0.9211 ± 0.0380 |
| hfl/chinese-macbert-base / lora (r=8, qkvo_ffn) | 5 | 0.8260 ± 0.0523 | 0.9145 ± 0.0242 | 0.8677 ± 0.0396 | 0.9427 ± 0.0197 | 0.8120 ± 0.0834 | 0.9102 ± 0.0315 | 0.0300 ± 0.0400 | 0.0100 ± 0.0200 | 0.0200 ± 0.0292 | 0.9877 ± 0.0070 |
| hfl/chinese-macbert-base / lora (r=8, qv) | 5 | 0.9261 ± 0.0062 | 0.9651 ± 0.0089 | 0.9451 ± 0.0049 | 0.7833 ± 0.0017 | 0.6734 ± 0.0191 | 0.7016 ± 0.0023 | 0.9400 ± 0.0200 | 0.8700 ± 0.0245 | 0.9050 ± 0.0100 | 0.9860 ± 0.0070 |
| hfl/chinese-roberta-wwm-ext / full | 5 | 0.6906 ± 0.0561 | 0.8301 ± 0.0331 | 0.7536 ± 0.0467 | 0.9276 ± 0.0163 | 0.7577 ± 0.0588 | 0.8920 ± 0.0255 | 0.0500 ± 0.0775 | 0.0300 ± 0.0245 | 0.0400 ± 0.0339 | 0.9737 ± 0.0166 |
| hfl/chinese-roberta-wwm-ext / lora (r=16, qv) | 5 | 0.9386 ± 0.0099 | 0.9735 ± 0.0030 | 0.9557 ± 0.0047 | 0.7883 ± 0.0050 | 0.6793 ± 0.0173 | 0.6980 ± 0.0021 | 0.9500 ± 0.0000 | 0.8900 ± 0.0200 | 0.9200 ± 0.0100 | 0.9895 ± 0.0035 |
| hfl/chinese-roberta-wwm-ext / lora (r=4, qv) | 5 | 0.9417 ± 0.0065 | 0.8940 ± 0.0230 | 0.9170 ± 0.0121 | 0.7627 ± 0.0090 | 0.6539 ± 0.0390 | 0.6981 ± 0.0040 | 0.8200 ± 0.0400 | 0.8400 ± 0.0374 | 0.8300 ± 0.0367 | 0.9088 ± 0.0252 |
| hfl/chinese-roberta-wwm-ext / lora (r=8, qkvo_ffn) | 5 | 0.7357 ± 0.0543 | 0.8711 ± 0.0367 | 0.7975 ± 0.0471 | 0.8480 ± 0.0642 | 0.6190 ± 0.1051 | 0.8363 ± 0.0545 | 0.4300 ± 0.3124 | 0.2100 ± 0.2267 | 0.3200 ± 0.2595 | 0.9965 ± 0.0043 |
| hfl/chinese-roberta-wwm-ext / lora (r=8, qv) | 5 | 0.9504 ± 0.0077 | 0.9687 ± 0.0070 | 0.9594 ± 0.0055 | 0.7944 ± 0.0034 | 0.6979 ± 0.0139 | 0.6990 ± 0.0030 | 0.9400 ± 0.0200 | 0.8800 ± 0.0245 | 0.9100 ± 0.0200 | 0.9860 ± 0.0043 |
| hfl/rbt3 / full | 5 | 0.9484 ± 0.0169 | 0.9699 ± 0.0066 | 0.9590 ± 0.0115 | 0.7964 ± 0.0060 | 0.7131 ± 0.0220 | 0.7019 ± 0.0048 | 0.9500 ± 0.0000 | 0.8700 ± 0.0400 | 0.9100 ± 0.0200 | 0.9912 ± 0.0000 |
| hfl/rbt3 / lora (r=16, qv) | 5 | 0.8105 ± 0.1464 | 0.8024 ± 0.1469 | 0.8054 ± 0.1447 | 0.7059 ± 0.0796 | 0.5228 ± 0.1436 | 0.7315 ± 0.0398 | 0.6800 ± 0.2135 | 0.6100 ± 0.2782 | 0.6450 ± 0.2426 | 0.8474 ± 0.1211 |
| hfl/rbt3 / lora (r=4, qv) | 5 | 0.5676 ± 0.3132 | 0.4277 ± 0.2481 | 0.4874 ± 0.2775 | 0.4619 ± 0.2441 | 0.2612 ± 0.1535 | 0.8065 ± 0.0623 | 0.3200 ± 0.2112 | 0.2900 ± 0.2375 | 0.3050 ± 0.2210 | 0.4807 ± 0.2630 |
| hfl/rbt3 / lora (r=8, qkvo_ffn) | 5 | 0.9620 ± 0.0028 | 0.9759 ± 0.0000 | 0.9689 ± 0.0014 | 0.8003 ± 0.0014 | 0.7275 ± 0.0103 | 0.6975 ± 0.0000 | 0.9500 ± 0.0000 | 0.9000 ± 0.0000 | 0.9250 ± 0.0000 | 0.9912 ± 0.0000 |
| hfl/rbt3 / lora (r=8, qv) | 5 | 0.7710 ± 0.2085 | 0.6458 ± 0.1943 | 0.7024 ± 0.2008 | 0.6346 ± 0.1516 | 0.4409 ± 0.1614 | 0.7623 ± 0.0584 | 0.4900 ± 0.2154 | 0.5100 ± 0.2615 | 0.5000 ± 0.2372 | 0.7035 ± 0.1776 |

### 1.2 成本与效率

## 2. 成本与效率 (mean ± std)

| config | trainable params | trainable ratio | ckpt bytes | train time (s) | peak GPU mem (MB) | CPU P50/P95 (ms) | GPU P50/P95 (ms) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| hfl/chinese-macbert-base / full | 101683977 ± 0 | 1.00000 | 406735908 | 2.21 ± 0.04 | 3323.7 | 38.31 / 63.92 | 3.99 / 5.91 |
| hfl/chinese-macbert-base / lora (r=16, qv) | 596745 ± 0 | 0.00583 | 2400297 | 1.67 ± 0.04 | 2136.7 | 43.62 / 82.34 | 6.28 / 7.92 |
| hfl/chinese-macbert-base / lora (r=4, qv) | 154377 ± 0 | 0.00152 | 630703 | 1.69 ± 0.07 | 2128.0 | 41.70 / 65.02 | 6.12 / 7.73 |
| hfl/chinese-macbert-base / lora (r=8, qkvo_ffn) | 1334025 ± 0 | 0.01295 | 5362608 | 2.01 ± 0.09 | 3189.1 | 52.94 / 76.83 | 9.43 / 14.29 |
| hfl/chinese-macbert-base / lora (r=8, qv) | 301833 ± 0 | 0.00296 | 1220552 | 1.68 ± 0.02 | 2130.9 | 41.44 / 73.93 | 5.97 / 7.23 |
| hfl/chinese-roberta-wwm-ext / full | 101683977 ± 0 | 1.00000 | 406735908 | 2.27 ± 0.08 | 3323.7 | 37.79 / 64.42 | 4.07 / 5.01 |
| hfl/chinese-roberta-wwm-ext / lora (r=16, qv) | 596745 ± 0 | 0.00583 | 2400306 | 1.80 ± 0.19 | 2136.7 | 42.13 / 71.71 | 6.07 / 6.31 |
| hfl/chinese-roberta-wwm-ext / lora (r=4, qv) | 154377 ± 0 | 0.00152 | 630712 | 1.77 ± 0.12 | 2128.0 | 43.31 / 77.50 | 6.17 / 7.12 |
| hfl/chinese-roberta-wwm-ext / lora (r=8, qkvo_ffn) | 1334025 ± 0 | 0.01295 | 5362617 | 1.94 ± 0.02 | 3189.1 | 48.23 / 78.70 | 9.28 / 11.62 |
| hfl/chinese-roberta-wwm-ext / lora (r=8, qv) | 301833 ± 0 | 0.00296 | 1220561 | 1.64 ± 0.02 | 2130.9 | 42.25 / 67.33 | 6.21 / 6.62 |
| hfl/rbt3 / full | 37893129 ± 0 | 1.00000 | 151572516 | 0.85 ± 0.03 | 1087.5 | 9.77 / 15.14 | 1.53 / 1.64 |
| hfl/rbt3 / lora (r=16, qv) | 154377 ± 0 | 0.00406 | 625705 | 0.69 ± 0.02 | 694.9 | 10.74 / 16.04 | 2.18 / 2.30 |
| hfl/rbt3 / lora (r=4, qv) | 43785 ± 0 | 0.00115 | 183311 | 0.65 ± 0.01 | 692.7 | 10.73 / 16.82 | 2.15 / 2.25 |
| hfl/rbt3 / lora (r=8, qkvo_ffn) | 338697 ± 0 | 0.00886 | 1366272 | 0.74 ± 0.03 | 956.4 | 12.78 / 18.60 | 3.01 / 3.15 |
| hfl/rbt3 / lora (r=8, qv) | 80649 ± 0 | 0.00212 | 330776 | 0.72 ± 0.02 | 693.4 | 10.98 / 18.00 | 2.15 / 2.27 |

### 1.3 Bootstrap 95% 置信区间（1000 次重采样，按 test 文档）

## 3. Bootstrap 95% CI (1000 resamples, test docs)

| config | e2e micro F1 | boundary F1 | neg+plan FP rate | explicit usage recall |
| --- | --- | --- | --- | --- |
| hfl/chinese-macbert-base / full | 0.9578 [0.9295, 0.9798] | 0.8787 [0.8220, 0.9222] | 0.0000 [0.0000, 0.0000] | 0.9947 [0.9861, 1.0000] |
| hfl/chinese-macbert-base / lora (r=16, qv) | 0.7812 [0.6883, 0.8570] | 0.9213 [0.8784, 0.9601] | 0.8500 [0.7523, 0.9400] | 0.9930 [0.9767, 1.0000] |
| hfl/chinese-macbert-base / lora (r=4, qv) | 0.7442 [0.6565, 0.8173] | 0.8713 [0.8262, 0.9086] | 0.7750 [0.6739, 0.8667] | 0.9211 [0.8848, 0.9523] |
| hfl/chinese-macbert-base / lora (r=8, qkvo_ffn) | 0.9423 [0.9032, 0.9700] | 0.8669 [0.8059, 0.9205] | 0.0200 [0.0000, 0.0455] | 0.9877 [0.9684, 1.0000] |
| hfl/chinese-macbert-base / lora (r=8, qv) | 0.7833 [0.6885, 0.8534] | 0.9451 [0.9081, 0.9728] | 0.9050 [0.8143, 0.9769] | 0.9860 [0.9690, 0.9977] |
| hfl/chinese-roberta-wwm-ext / full | 0.9273 [0.8823, 0.9588] | 0.7526 [0.6609, 0.8336] | 0.0400 [0.0045, 0.0875] | 0.9737 [0.9398, 0.9940] |
| hfl/chinese-roberta-wwm-ext / lora (r=16, qv) | 0.7883 [0.6979, 0.8617] | 0.9556 [0.9201, 0.9822] | 0.9200 [0.8333, 0.9947] | 0.9895 [0.9696, 1.0000] |
| hfl/chinese-roberta-wwm-ext / lora (r=4, qv) | 0.7629 [0.6750, 0.8325] | 0.9172 [0.8744, 0.9522] | 0.8300 [0.7190, 0.9369] | 0.9088 [0.8583, 0.9495] |
| hfl/chinese-roberta-wwm-ext / lora (r=8, qkvo_ffn) | 0.8434 [0.7683, 0.8963] | 0.7967 [0.7167, 0.8697] | 0.3200 [0.2375, 0.4143] | 0.9965 [0.9881, 1.0000] |
| hfl/chinese-roberta-wwm-ext / lora (r=8, qv) | 0.7943 [0.7042, 0.8643] | 0.9594 [0.9262, 0.9865] | 0.9100 [0.8077, 0.9941] | 0.9860 [0.9657, 1.0000] |
| hfl/rbt3 / full | 0.7963 [0.7021, 0.8620] | 0.9589 [0.9211, 0.9857] | 0.9100 [0.8200, 0.9818] | 0.9912 [0.9712, 1.0000] |
| hfl/rbt3 / lora (r=16, qv) | 0.7082 [0.6172, 0.7749] | 0.8048 [0.7516, 0.8526] | 0.6450 [0.5300, 0.7438] | 0.8474 [0.8036, 0.8879] |
| hfl/rbt3 / lora (r=4, qv) | 0.4750 [0.4149, 0.5257] | 0.4993 [0.4469, 0.5405] | 0.3050 [0.2044, 0.4000] | 0.4807 [0.4274, 0.5301] |
| hfl/rbt3 / lora (r=8, qkvo_ffn) | 0.8003 [0.7048, 0.8718] | 0.9689 [0.9322, 0.9945] | 0.9250 [0.8409, 1.0000] | 0.9912 [0.9710, 1.0000] |
| hfl/rbt3 / lora (r=8, qv) | 0.6370 [0.5509, 0.7052] | 0.7057 [0.6556, 0.7508] | 0.5000 [0.4000, 0.6059] | 0.7035 [0.6343, 0.7648] |

### 1.4 Paired Bootstrap 显著性（节选，完整 210 组见 JSON）

| metric | A | B | delta [95% CI] | p-value | significant (p<0.05) |
| --- | --- | --- | --- | --- | --- |
| e2e_micro_f1 | hfl/chinese-macbert-base / full | hfl/chinese-macbert-base / lora (r=8, qkvo_ffn) | +0.0155 [+0.0029, +0.0311] | 0.0100 | yes |
| boundary_f1 | hfl/chinese-macbert-base / full | hfl/chinese-macbert-base / lora (r=8, qkvo_ffn) | +0.0118 [-0.0176, +0.0468] | 0.4660 | no |
| e2e_micro_f1 | hfl/chinese-macbert-base / full | hfl/chinese-roberta-wwm-ext / full | +0.0305 [+0.0093, +0.0606] | 0.0000 | yes |
| boundary_f1 | hfl/chinese-macbert-base / full | hfl/chinese-roberta-wwm-ext / full | +0.1261 [+0.0749, +0.1862] | 0.0000 | yes |
| e2e_micro_f1 | hfl/chinese-macbert-base / lora (r=8, qkvo_ffn) | hfl/chinese-roberta-wwm-ext / lora (r=8, qkvo_ffn) | +0.0989 [+0.0588, +0.1586] | 0.0000 | yes |
| boundary_f1 | hfl/chinese-macbert-base / lora (r=8, qkvo_ffn) | hfl/chinese-roberta-wwm-ext / lora (r=8, qkvo_ffn) | +0.0702 [+0.0212, +0.1177] | 0.0040 | yes |
| e2e_micro_f1 | hfl/chinese-macbert-base / lora (r=8, qkvo_ffn) | hfl/rbt3 / lora (r=8, qkvo_ffn) | +0.1420 [+0.0864, +0.2182] | 0.0000 | yes |
| boundary_f1 | hfl/chinese-macbert-base / lora (r=8, qkvo_ffn) | hfl/rbt3 / lora (r=8, qkvo_ffn) | -0.1020 [-0.1546, -0.0610] | 0.0000 | yes |
| e2e_micro_f1 | hfl/chinese-roberta-wwm-ext / full | hfl/chinese-roberta-wwm-ext / lora (r=8, qkvo_ffn) | +0.0840 [+0.0467, +0.1315] | 0.0000 | yes |
| boundary_f1 | hfl/chinese-roberta-wwm-ext / full | hfl/chinese-roberta-wwm-ext / lora (r=8, qkvo_ffn) | -0.0441 [-0.0841, -0.0122] | 0.0020 | yes |
| e2e_micro_f1 | hfl/chinese-roberta-wwm-ext / full | hfl/chinese-roberta-wwm-ext / lora (r=8, qv) | +0.1330 [+0.0762, +0.2053] | 0.0000 | yes |
| boundary_f1 | hfl/chinese-roberta-wwm-ext / full | hfl/chinese-roberta-wwm-ext / lora (r=8, qv) | -0.2068 [-0.2876, -0.1338] | 0.0000 | yes |
| e2e_micro_f1 | hfl/rbt3 / full | hfl/rbt3 / lora (r=8, qkvo_ffn) | -0.0039 [-0.0097, +0.0018] | 0.1940 | no |
| boundary_f1 | hfl/rbt3 / full | hfl/rbt3 / lora (r=8, qkvo_ffn) | -0.0100 [-0.0169, -0.0047] | 0.0000 | yes |

完整 210 组配对检验见 `results/exp1_aggregate/exp1_aggregate.json`（`paired_bootstrap`）与 `results/exp1_aggregate/exp1_summary.md` 第 4 节。

**主要发现**：
- `macbert-base / full` 取得最高 e2e micro F1 **0.9579 ± 0.0091**，但需训练全部 101.7M 参数（checkpoint 约 406.7 MB、GPU 显存峰值约 3324 MB）。
- 轻量 LoRA 中 **`macbert-base / lora (r=8, qkvo_ffn)` 最优**：e2e micro F1 **0.9427 ± 0.0197**、boundary F1 0.8677、neg+plan 误报率仅 **0.0200**，可训练参数 1.334M（**1.30%**），ckpt 5.36 MB、GPU P50/P95 9.43/14.29 ms；与 full 的 e2e 差异 +0.0155（p=0.010，full 更高）但边界/上下文取舍明显。
- 仅注意力 qv 的 LoRA（r=4/8/16）语境区分弱（e2e F1 0.74–0.79），因此 **Exp2/生产选型采用 qkvo_ffn**；这也说明 LoRA 目标模块比秩更关键。
- `rbt3 / lora (r=8, qkvo_ffn)` e2e **0.8003**、可训练参数 338.7K（0.89%），在 38M 小基座上兼顾延迟（GPU P50 3.01 ms）与效果。

---

## Exp 2：大小模型协同四路对照 + 置信度路由 Pareto

> 小模型统一使用 Exp1 最优轻量 LoRA：`hfl/chinese-macbert-base` + `lora (r=8, qkvo_ffn, seed=42)`；LLM 为 `Qwen/Qwen2.5-7B-Instruct`（hf_local，bfloat16，`do_sample=False`，`max_new_tokens=384`）。
> `hf_local` 后端已启用 **batch_size=8 + `padding_side='left'` + `attention_mask`** 批量推理；单请求延迟在同一次模型加载后单独用 `batch_size=1` 抽取 15 条实测。
> 定价为可配置的公开 API 单价假设（input 0.50 / output 1.50 USD per 1M tokens），成本列由实测 token 数计算，可按实际价目用 CLI 参数覆盖。

### 2.1 0-shot（68 条冻结 test 文档）

| system | e2e micro F1 | boundary F1 | context acc | neg+plan FP | explicit recall | P50/P95 amortized latency (ms) | cost / 1k resumes (USD) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| sys1_dict | 0.8143 | 1.0000 | 0.6867 | 1.0000 | 1.0000 | 0.0 / 0.0 | 0.0000 |
| sys2_small_lora | 0.9487 | 0.8636 | 0.9013 | 0.0000 | 0.9737 | 9.6 / 12.0 | 0.0000 |
| sys3_llm | 0.9683 | 0.9816 | 0.9938 | 0.0000 | 0.9386 | 494.5 / 739.2 | 0.4938 |

- LLM token 统计: prompt=24035, completion=14372；校验: parse_errors=10, trace_failures=2, valid_spans=160 / raw_items=162
- 批推理: batch_size=8，batches=9，吞吐 **2.201 docs/s**，均摊单文档 P50/P95 = 494.5 / 739.2 ms
- 单请求延迟（batch_size=1，确定性抽样 15 条实测）: P50/P95 = **1157.0 / 2878.0 ms**

| tau | LLM 路由占比 | e2e micro F1 | boundary F1 | neg+plan FP | explicit recall | avg latency (ms) | P95 latency (ms) | cost / 1k (USD) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0.50 | 35.3% (24/68) | 0.9658 | 0.9940 | 0.0000 | 0.9912 | 162.9 | 520.2 | 0.1642 |
| 0.60 | 35.3% (24/68) | 0.9658 | 0.9940 | 0.0000 | 0.9912 | 162.9 | 520.2 | 0.1642 |
| 0.70 | 36.8% (25/68) | 0.9700 | 0.9940 | 0.0000 | 0.9912 | 171.3 | 557.7 | 0.1730 |
| 0.80 | 41.2% (28/68) | 0.9826 | 0.9940 | 0.0000 | 0.9912 | 185.6 | 577.9 | 0.1899 |
| 0.85 | 42.6% (29/68) | 0.9869 | 0.9940 | 0.0000 | 0.9912 | 191.5 | 577.9 | 0.1967 |
| 0.90 | 45.6% (31/68) | 0.9956 | 1.0000 | 0.0000 | 1.0000 | 205.6 | 577.9 | 0.2122 |
| 0.95 | 51.5% (35/68) | 0.9912 | 0.9970 | 0.0000 | 0.9912 | 233.3 | 577.9 | 0.2436 |

- 配置: small=`hfl/chinese-macbert-base` + LoRA `ml/benchmarks/results/exp1_runs/checkpoints/hfl_chinese_macbert_base_lora_r8_qkvo_ffn_seed42`; LLM=`Qwen/Qwen2.5-7B-Instruct` hf_local bfloat16, shot=0, max_new_tokens=384；单价假设 in=0.50 / out=1.50 USD per 1M tokens（可由 CLI 覆盖）。

### 2.2 3-shot（68 条冻结 test 文档）

| system | e2e micro F1 | boundary F1 | context acc | neg+plan FP | explicit recall | P50/P95 amortized latency (ms) | cost / 1k resumes (USD) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| sys1_dict | 0.8143 | 1.0000 | 0.6867 | 1.0000 | 1.0000 | 0.0 / 0.0 | 0.0000 |
| sys2_small_lora | 0.9487 | 0.8636 | 0.9013 | 0.0000 | 0.9737 | 9.9 / 10.7 | 0.0000 |
| sys3_llm | 0.9867 | 0.9847 | 1.0000 | 0.0000 | 0.9737 | 411.6 / 585.4 | 0.5769 |

- LLM token 统计: prompt=44639, completion=11272；校验: parse_errors=1, trace_failures=3, valid_spans=161 / raw_items=164
- 批推理: batch_size=8，batches=9，吞吐 **2.475 docs/s**，均摊单文档 P50/P95 = 411.6 / 585.4 ms
- 单请求延迟（batch_size=1，确定性抽样 15 条实测）: P50/P95 = **1114.9 / 2319.9 ms**

| tau | LLM 路由占比 | e2e micro F1 | boundary F1 | neg+plan FP | explicit recall | avg latency (ms) | P95 latency (ms) | cost / 1k (USD) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0.50 | 35.3% (24/68) | 0.9614 | 0.9848 | 0.0000 | 0.9825 | 148.3 | 455.6 | 0.1951 |
| 0.60 | 35.3% (24/68) | 0.9614 | 0.9848 | 0.0000 | 0.9825 | 148.3 | 455.6 | 0.1951 |
| 0.70 | 36.8% (25/68) | 0.9655 | 0.9848 | 0.0000 | 0.9825 | 155.0 | 462.2 | 0.2043 |
| 0.80 | 41.2% (28/68) | 0.9782 | 0.9848 | 0.0000 | 0.9825 | 169.7 | 465.7 | 0.2269 |
| 0.85 | 42.6% (29/68) | 0.9825 | 0.9848 | 0.0000 | 0.9825 | 175.5 | 465.7 | 0.2354 |
| 0.90 | 45.6% (31/68) | 0.9912 | 0.9909 | 0.0000 | 0.9912 | 187.7 | 465.7 | 0.2530 |
| 0.95 | 51.5% (35/68) | 0.9868 | 0.9878 | 0.0000 | 0.9825 | 212.1 | 465.7 | 0.2888 |

- 配置: small=`hfl/chinese-macbert-base` + LoRA `ml/benchmarks/results/exp1_runs/checkpoints/hfl_chinese_macbert_base_lora_r8_qkvo_ffn_seed42`; LLM=`Qwen/Qwen2.5-7B-Instruct` hf_local bfloat16, shot=3, max_new_tokens=384；单价假设 in=0.50 / out=1.50 USD per 1M tokens（可由 CLI 覆盖）。

**主要发现**：
- 0-shot 下，级联在 `tau=0.90` 时 e2e micro F1 达到 **0.9956**，高于纯 LLM 0.9683 与纯小模型 0.9487，同时仅路由 **45.6%**（31/68）文档给 LLM，平均延迟 205.6 ms（纯 LLM 均摊 494.5 ms），每千份成本 0.2122 USD（纯 LLM 0.4938 USD）。
- 3-shot 下纯 LLM 提升至 0.9867，但级联 `tau=0.90` 仍以 45.6% 路由达到 **0.9912**，平均延迟 187.7 ms、成本 0.2530 USD/1k。
- 批处理吞吐 2.20–2.48 docs/s；单请求（bs=1）P50/P95 约 1.11–1.16 s / 2.32–2.88 s，证明批推理约带来 2.3–2.6× 吞吐提升，但级联的核心收益来自**路由**而非批处理本身。
- 小模型边界 F1 0.8636 略低于 LLM 0.98+，因此级联在低置信文档上仍依赖 LLM 精校；路由规则为文档级 `min(span_conf) < tau`。
- **统计口径提示**：本实验中 `tau` 阈值扫描与最优工作点（`tau=0.90`）是在同一份 68 条冻结 `test` 集上完成的事后 Pareto 扫描（oracle upper bound），未单独在 `dev` 集上做阈值定标，因此最优点的绝对 F1 偏乐观；后续若部署线上级联路由，需在独立 `dev` 集选定单一 `tau` 后再在未见测试集做单点复核。

---

## Exp 3：混合召回权重寻优 + FAISS 扩容压测

### 3.1 权重寻优（val 16 岗位）与五系统对比（test 24 岗位）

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

**说明与局限**：`recall_bench_v2` 的技能结构化信号在合成数据上显著强于单向量 BGE，因此 val 网格搜索选出 `(w_vec, w_skill, w_tfidf)=(0.00, 1.00, 0.00)`；这与线上 `recall_service` 的三路融合（BGE 0.55 / 技能 0.35 / meta 0.10）口径不同，不能直接替换线上权重。BGE 单向量 Recall@5 0.1305 / NDCG@10 0.5213，等权融合 NDCG@10 0.9551（相对 BGE-only 显著提升 p≈0.000），技能结构化的作用在本题构建的岗位/技能刻画下占主导。

### 3.2 FAISS / numpy 1k–100k 扩容压测（512 维，100 queries/size）

# Exp3 FAISS / numpy 检索扩容压测结果

- dim: 512, top_k: 10, queries/size: 100, seed: 20261118
- faiss available: True (version: 1.16.1)
- HNSW params: M=32, efConstruction=200, efSearch=256

| n_vectors | backend | build (s) | memory (MB) | P50 (ms) | P95 (ms) | P99 (ms) | QPS | Top-10 Recall@10 (vs exact) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1000 | numpy_linear | 0.0000 | 1.95 | 0.0271 | 0.0384 | 0.0494 | 33448.8 | 1.0000 |
| 1000 | faiss_flat_ip | 0.0013 | 1.95 | 0.0650 | 0.0855 | 0.0969 | 14179.5 | 1.0000 |
| 1000 | faiss_hnsw | 0.2543 | 2.27 | 0.1524 | 0.1748 | 0.1844 | 6445.0 | 1.0000 |
| 10000 | numpy_linear | 0.0000 | 19.53 | 0.0571 | 0.0699 | 0.0719 | 16909.5 | 1.0000 |
| 10000 | faiss_flat_ip | 0.0043 | 19.53 | 0.6580 | 0.6736 | 0.9955 | 1487.3 | 1.0000 |
| 10000 | faiss_hnsw | 1.2878 | 22.71 | 0.9272 | 1.0520 | 1.3803 | 1012.9 | 0.9650 |
| 50000 | numpy_linear | 0.0000 | 97.66 | 0.2960 | 0.3268 | 0.3411 | 3348.6 | 1.0000 |
| 50000 | faiss_flat_ip | 0.0219 | 97.66 | 3.6052 | 3.6296 | 5.5098 | 273.5 | 1.0000 |
| 50000 | faiss_hnsw | 1.9598 | 113.53 | 1.3700 | 1.5215 | 1.6148 | 719.3 | 0.6170 |
| 100000 | numpy_linear | 0.0000 | 195.31 | 0.5146 | 0.5679 | 0.6037 | 1913.9 | 1.0000 |
| 100000 | faiss_flat_ip | 0.0461 | 195.31 | 7.1548 | 7.4836 | 12.8710 | 136.3 | 1.0000 |
| 100000 | faiss_hnsw | 4.0873 | 227.05 | 1.1466 | 1.2724 | 1.4537 | 824.9 | 0.4330 |

说明：延迟为单次查询实测（逐条循环）；numpy 内存为向量矩阵实际字节数，FAISS 内存为基于向量与图结构的估算值（`memory_is_estimate=true`）；Top-10 Recall@10 以 numpy 精确内积检索为参考，HNSW 近似结果与 FlatIP 一致性由该指标反映。

**说明**：HNSW 采用 M=32、efConstruction=200、efSearch=256；100k 随机 512 维单位向量上，HNSW 单查询 P50 仅 1.15 ms（比 numpy 精确扫描 0.51 ms 略高、比 FlatIP 7.15 ms 低），但 Top-10 Recall@10 回退至 0.4330，体现近似索引在高维随机数据上的精度-延迟权衡；实际生产需在真实向量分布上重新标定 HNSW 参数与多租户过滤（见 ADR 004）。FAISS 内存为估算值（`memory_is_estimate=true`）。

---

## Exp 4：BGE 招聘领域对比学习微调（LoRA）

- 训练集：`bge_train_triplets` 1080 组（`missing_core_skill` 540 / `negated_experience` 540），与 Exp3 frozen test **严格零重叠**（job_id / candidate_id / template family / text 交集均空，单测强制断言）。
- 模型：`BAAI/bge-small-zh-v1.5` + LoRA（r=8, alpha=16, targets=qv, lr=2e-5, 3 epochs, batch 32, temperature=0.05, InfoNCE 对称正负样本）；可训练参数 **65,536（0.27%）**，训练损失 2.1562 → final 1.9315（首 batch 2.1562 → 末 batch 1.5227），耗时 4.44 s，峰值显存 1030.6 MB，适配器 270,594 bytes。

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

**结论（如实报告）**：在当前 24 个 test 岗位 / 240 候选人的合成基准上，领域 LoRA 微调对单向量路 NDCG@10 仅 +0.0100（p=0.574），Recall@5 略降 -0.0106（p=0.220）；接入三路融合后 NDCG@10 +0.0003（p=0.742），均**未达到统计显著**。这说明 3 epoch、1080 组对比样本不足以显著改变 BGE 在该合成任务上的排序，后续可扩大训练三元组与难负例比例，或对全量 BGE 做更大规模微调；本结果不构成“领域微调已显著提升”的结论。

---

## 产物与复现

- 结果归档：`ml/benchmarks/results/`（96 个文件，含 75 个 Exp1 run JSON、聚合 JSON/MD、Exp2 两次 shot、Exp3/FAISS、Exp4 评测与轻量 adapter）；`ml/benchmarks/results/exp4_bge/adapter/adapter_model.safetensors` 仅 **259 KB**（< 5 MB），校验见同目录 `SHA256SUMS.txt` 与结果根目录 `SHA256SUMS.txt`。
- 说明：Exp1 的 60 个 LoRA adapter（每份约 0.3–5.4 MB）与 full checkpoint 未随结果入库，可由下方命令复现（`results/exp1_runs` 仅保留 JSON 指标）。
- 远端 4 卡全量执行命令（仓库根目录）：

```bash
# 依赖：torch transformers peft accelerate faiss-cpu scikit-learn scipy sentencepiece
PYTHON_BIN=python GPUS="0,1,2,3" EXP1_LORA_CONFIGS="4:qv 8:qv 16:qv 8:qkvo_ffn" \
  EXP1_NBOOT=1000 bash ml/benchmarks/run_gpu_suite.sh --gpus 0,1,2,3 --out-dir results_bundle

# 单步复现（与脚本等价）
python ml/benchmarks/exp1_skill_ner/run_exp1.py --models hfl/rbt3 hfl/chinese-roberta-wwm-ext hfl/chinese-macbert-base \
  --strategies full lora --lora-r 4 --seeds 42,43,44,45,46 --out-dir results_bundle/exp1_runs
# （LoRA 4 configs 由 run_gpu_suite.sh 循环编排，聚合：）
python ml/benchmarks/exp1_skill_ner/aggregate_exp1.py --runs-dir results_bundle/exp1_runs --out-dir results_bundle/exp1_aggregate --n-boot 1000

# Exp2（Exp1 最优 LoRA = macbert-base lora r8 qkvo_ffn seed42）
python ml/benchmarks/exp2_hybrid_cascade/run_exp2.py --small-backend torch --base-model hfl/chinese-macbert-base \
  --adapter-path results_bundle/exp1_runs/checkpoints/hfl_chinese_macbert_base_lora_r8_qkvo_ffn_seed42 \
  --llm-backend hf_local --model Qwen/Qwen2.5-7B-Instruct --shot 3 --llm-batch-size 8 --single-latency-docs 15 \
  --out-dir results_bundle/exp2_qwen_3shot

# Exp3 召回 + FAISS
python ml/benchmarks/exp3_hybrid_recall_faiss/run_exp3_recall.py --embed-backend hf --embed-model BAAI/bge-small-zh-v1.5 --out-dir results_bundle/exp3_recall
python ml/benchmarks/exp3_hybrid_recall_faiss/bench_faiss_scaling.py --sizes 1000,10000,50000,100000 --queries 100 --out-dir results_bundle/exp3_faiss

# Exp4 训练 + 对比评测
python ml/benchmarks/exp4_bge_domain_ft/train_bge_lora.py --base-model BAAI/bge-small-zh-v1.5 --strategy lora \
  --lora-r 8 --lora-targets qv --epochs 3 --batch-size 32 --out-dir results_bundle/exp4_bge
python ml/benchmarks/exp4_bge_domain_ft/eval_bge_comparison.py --orig-backend hf --ft-backend hf \
  --ft-adapter ml/benchmarks/results/exp4_bge/adapter --base-model BAAI/bge-small-zh-v1.5 --out-dir results_bundle/exp4_eval
```

> 本地 CPU 快速验证仍可用各脚本 `--smoke`（纯 Python/numpy toy/hash 后端，仅验证流程与指标实现，**不代表真实模型效果**）；真实指标以本文件与 `ml/benchmarks/results/` 为准。
