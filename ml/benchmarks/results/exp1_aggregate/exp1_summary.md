# Exp1 技能抽取聚合结果 (multi-seed)

- runs: 75 | configs: 15 | bootstrap resamples: 1000 | seed: 20261115
- 说明: mean ± std 在 seed 维度计算；Bootstrap 95% CI 在 test 文档维度重采样（1000 次，per-doc counts 在 seed 间平均）；Paired Bootstrap 对同一批 test 文档配对重采样。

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

## 4. Paired Bootstrap 显著性检验 (delta = A - B)

| metric | A | B | delta (95% CI) | p-value | significant (p<0.05) |
| --- | --- | --- | --- | --- | --- |
| e2e_micro_f1 | hfl/chinese-macbert-base / full | hfl/chinese-macbert-base / lora (r=16, qv) | +0.1765 [+0.1080, +0.2599] | 0.0000 | yes |
| boundary_f1 | hfl/chinese-macbert-base / full | hfl/chinese-macbert-base / lora (r=16, qv) | -0.0426 [-0.0806, -0.0092] | 0.0100 | yes |
| e2e_micro_f1 | hfl/chinese-macbert-base / full | hfl/chinese-macbert-base / lora (r=4, qv) | +0.2136 [+0.1515, +0.2910] | 0.0000 | yes |
| boundary_f1 | hfl/chinese-macbert-base / full | hfl/chinese-macbert-base / lora (r=4, qv) | +0.0074 [-0.0244, +0.0424] | 0.6820 | no |
| e2e_micro_f1 | hfl/chinese-macbert-base / full | hfl/chinese-macbert-base / lora (r=8, qkvo_ffn) | +0.0155 [+0.0029, +0.0311] | 0.0100 | yes |
| boundary_f1 | hfl/chinese-macbert-base / full | hfl/chinese-macbert-base / lora (r=8, qkvo_ffn) | +0.0118 [-0.0176, +0.0468] | 0.4660 | no |
| e2e_micro_f1 | hfl/chinese-macbert-base / full | hfl/chinese-macbert-base / lora (r=8, qv) | +0.1745 [+0.1110, +0.2613] | 0.0000 | yes |
| boundary_f1 | hfl/chinese-macbert-base / full | hfl/chinese-macbert-base / lora (r=8, qv) | -0.0664 [-0.1069, -0.0334] | 0.0000 | yes |
| e2e_micro_f1 | hfl/chinese-macbert-base / full | hfl/chinese-roberta-wwm-ext / full | +0.0305 [+0.0093, +0.0606] | 0.0000 | yes |
| boundary_f1 | hfl/chinese-macbert-base / full | hfl/chinese-roberta-wwm-ext / full | +0.1261 [+0.0749, +0.1862] | 0.0000 | yes |
| e2e_micro_f1 | hfl/chinese-macbert-base / full | hfl/chinese-roberta-wwm-ext / lora (r=16, qv) | +0.1695 [+0.1066, +0.2510] | 0.0000 | yes |
| boundary_f1 | hfl/chinese-macbert-base / full | hfl/chinese-roberta-wwm-ext / lora (r=16, qv) | -0.0769 [-0.1169, -0.0444] | 0.0000 | yes |
| e2e_micro_f1 | hfl/chinese-macbert-base / full | hfl/chinese-roberta-wwm-ext / lora (r=4, qv) | +0.1949 [+0.1360, +0.2758] | 0.0000 | yes |
| boundary_f1 | hfl/chinese-macbert-base / full | hfl/chinese-roberta-wwm-ext / lora (r=4, qv) | -0.0385 [-0.0800, +0.0014] | 0.0580 | no |
| e2e_micro_f1 | hfl/chinese-macbert-base / full | hfl/chinese-roberta-wwm-ext / lora (r=8, qkvo_ffn) | +0.1144 [+0.0714, +0.1850] | 0.0000 | yes |
| boundary_f1 | hfl/chinese-macbert-base / full | hfl/chinese-roberta-wwm-ext / lora (r=8, qkvo_ffn) | +0.0820 [+0.0394, +0.1266] | 0.0000 | yes |
| e2e_micro_f1 | hfl/chinese-macbert-base / full | hfl/chinese-roberta-wwm-ext / lora (r=8, qv) | +0.1634 [+0.1043, +0.2459] | 0.0000 | yes |
| boundary_f1 | hfl/chinese-macbert-base / full | hfl/chinese-roberta-wwm-ext / lora (r=8, qv) | -0.0807 [-0.1209, -0.0461] | 0.0000 | yes |
| e2e_micro_f1 | hfl/chinese-macbert-base / full | hfl/rbt3 / full | +0.1614 [+0.0971, +0.2395] | 0.0000 | yes |
| boundary_f1 | hfl/chinese-macbert-base / full | hfl/rbt3 / full | -0.0802 [-0.1169, -0.0476] | 0.0000 | yes |
| e2e_micro_f1 | hfl/chinese-macbert-base / full | hfl/rbt3 / lora (r=16, qv) | +0.2496 [+0.1868, +0.3244] | 0.0000 | yes |
| boundary_f1 | hfl/chinese-macbert-base / full | hfl/rbt3 / lora (r=16, qv) | +0.0739 [+0.0360, +0.1141] | 0.0000 | yes |
| e2e_micro_f1 | hfl/chinese-macbert-base / full | hfl/rbt3 / lora (r=4, qv) | +0.4827 [+0.4382, +0.5373] | 0.0000 | yes |
| boundary_f1 | hfl/chinese-macbert-base / full | hfl/rbt3 / lora (r=4, qv) | +0.3794 [+0.3277, +0.4318] | 0.0000 | yes |
| e2e_micro_f1 | hfl/chinese-macbert-base / full | hfl/rbt3 / lora (r=8, qkvo_ffn) | +0.1575 [+0.0955, +0.2351] | 0.0000 | yes |
| boundary_f1 | hfl/chinese-macbert-base / full | hfl/rbt3 / lora (r=8, qkvo_ffn) | -0.0902 [-0.1337, -0.0560] | 0.0000 | yes |
| e2e_micro_f1 | hfl/chinese-macbert-base / full | hfl/rbt3 / lora (r=8, qv) | +0.3208 [+0.2638, +0.3892] | 0.0000 | yes |
| boundary_f1 | hfl/chinese-macbert-base / full | hfl/rbt3 / lora (r=8, qv) | +0.1730 [+0.1269, +0.2238] | 0.0000 | yes |
| e2e_micro_f1 | hfl/chinese-macbert-base / lora (r=16, qv) | hfl/chinese-macbert-base / lora (r=4, qv) | +0.0371 [+0.0087, +0.0668] | 0.0120 | yes |
| boundary_f1 | hfl/chinese-macbert-base / lora (r=16, qv) | hfl/chinese-macbert-base / lora (r=4, qv) | +0.0500 [+0.0188, +0.0846] | 0.0020 | yes |
| e2e_micro_f1 | hfl/chinese-macbert-base / lora (r=16, qv) | hfl/chinese-macbert-base / lora (r=8, qkvo_ffn) | -0.1610 [-0.2389, -0.0982] | 0.0000 | yes |
| boundary_f1 | hfl/chinese-macbert-base / lora (r=16, qv) | hfl/chinese-macbert-base / lora (r=8, qkvo_ffn) | +0.0544 [+0.0077, +0.1027] | 0.0160 | yes |
| e2e_micro_f1 | hfl/chinese-macbert-base / lora (r=16, qv) | hfl/chinese-macbert-base / lora (r=8, qv) | -0.0020 [-0.0086, +0.0051] | 0.5980 | no |
| boundary_f1 | hfl/chinese-macbert-base / lora (r=16, qv) | hfl/chinese-macbert-base / lora (r=8, qv) | -0.0238 [-0.0489, -0.0036] | 0.0200 | yes |
| e2e_micro_f1 | hfl/chinese-macbert-base / lora (r=16, qv) | hfl/chinese-roberta-wwm-ext / full | -0.1461 [-0.2209, -0.0856] | 0.0000 | yes |
| boundary_f1 | hfl/chinese-macbert-base / lora (r=16, qv) | hfl/chinese-roberta-wwm-ext / full | +0.1687 [+0.1067, +0.2406] | 0.0000 | yes |
| e2e_micro_f1 | hfl/chinese-macbert-base / lora (r=16, qv) | hfl/chinese-roberta-wwm-ext / lora (r=16, qv) | -0.0070 [-0.0160, +0.0009] | 0.0960 | no |
| boundary_f1 | hfl/chinese-macbert-base / lora (r=16, qv) | hfl/chinese-roberta-wwm-ext / lora (r=16, qv) | -0.0344 [-0.0583, -0.0124] | 0.0000 | yes |
| e2e_micro_f1 | hfl/chinese-macbert-base / lora (r=16, qv) | hfl/chinese-roberta-wwm-ext / lora (r=4, qv) | +0.0183 [-0.0100, +0.0460] | 0.1960 | no |
| boundary_f1 | hfl/chinese-macbert-base / lora (r=16, qv) | hfl/chinese-roberta-wwm-ext / lora (r=4, qv) | +0.0041 [-0.0387, +0.0420] | 0.7520 | no |
| e2e_micro_f1 | hfl/chinese-macbert-base / lora (r=16, qv) | hfl/chinese-roberta-wwm-ext / lora (r=8, qkvo_ffn) | -0.0621 [-0.0929, -0.0339] | 0.0000 | yes |
| boundary_f1 | hfl/chinese-macbert-base / lora (r=16, qv) | hfl/chinese-roberta-wwm-ext / lora (r=8, qkvo_ffn) | +0.1246 [+0.0725, +0.1862] | 0.0000 | yes |
| e2e_micro_f1 | hfl/chinese-macbert-base / lora (r=16, qv) | hfl/chinese-roberta-wwm-ext / lora (r=8, qv) | -0.0131 [-0.0238, -0.0037] | 0.0160 | yes |
| boundary_f1 | hfl/chinese-macbert-base / lora (r=16, qv) | hfl/chinese-roberta-wwm-ext / lora (r=8, qv) | -0.0381 [-0.0646, -0.0148] | 0.0000 | yes |
| e2e_micro_f1 | hfl/chinese-macbert-base / lora (r=16, qv) | hfl/rbt3 / full | -0.0151 [-0.0252, -0.0058] | 0.0000 | yes |
| boundary_f1 | hfl/chinese-macbert-base / lora (r=16, qv) | hfl/rbt3 / full | -0.0376 [-0.0632, -0.0175] | 0.0000 | yes |
| e2e_micro_f1 | hfl/chinese-macbert-base / lora (r=16, qv) | hfl/rbt3 / lora (r=16, qv) | +0.0730 [+0.0382, +0.1079] | 0.0000 | yes |
| boundary_f1 | hfl/chinese-macbert-base / lora (r=16, qv) | hfl/rbt3 / lora (r=16, qv) | +0.1165 [+0.0818, +0.1541] | 0.0000 | yes |
| e2e_micro_f1 | hfl/chinese-macbert-base / lora (r=16, qv) | hfl/rbt3 / lora (r=4, qv) | +0.3062 [+0.2465, +0.3632] | 0.0000 | yes |
| boundary_f1 | hfl/chinese-macbert-base / lora (r=16, qv) | hfl/rbt3 / lora (r=4, qv) | +0.4220 [+0.3666, +0.4826] | 0.0000 | yes |
| e2e_micro_f1 | hfl/chinese-macbert-base / lora (r=16, qv) | hfl/rbt3 / lora (r=8, qkvo_ffn) | -0.0191 [-0.0312, -0.0085] | 0.0000 | yes |
| boundary_f1 | hfl/chinese-macbert-base / lora (r=16, qv) | hfl/rbt3 / lora (r=8, qkvo_ffn) | -0.0476 [-0.0753, -0.0231] | 0.0000 | yes |
| e2e_micro_f1 | hfl/chinese-macbert-base / lora (r=16, qv) | hfl/rbt3 / lora (r=8, qv) | +0.1442 [+0.0874, +0.1999] | 0.0000 | yes |
| boundary_f1 | hfl/chinese-macbert-base / lora (r=16, qv) | hfl/rbt3 / lora (r=8, qv) | +0.2156 [+0.1670, +0.2705] | 0.0000 | yes |
| e2e_micro_f1 | hfl/chinese-macbert-base / lora (r=4, qv) | hfl/chinese-macbert-base / lora (r=8, qkvo_ffn) | -0.1981 [-0.2742, -0.1364] | 0.0000 | yes |
| boundary_f1 | hfl/chinese-macbert-base / lora (r=4, qv) | hfl/chinese-macbert-base / lora (r=8, qkvo_ffn) | +0.0044 [-0.0367, +0.0442] | 0.8980 | no |
| e2e_micro_f1 | hfl/chinese-macbert-base / lora (r=4, qv) | hfl/chinese-macbert-base / lora (r=8, qv) | -0.0391 [-0.0647, -0.0126] | 0.0020 | yes |
| boundary_f1 | hfl/chinese-macbert-base / lora (r=4, qv) | hfl/chinese-macbert-base / lora (r=8, qv) | -0.0738 [-0.1012, -0.0498] | 0.0000 | yes |
| e2e_micro_f1 | hfl/chinese-macbert-base / lora (r=4, qv) | hfl/chinese-roberta-wwm-ext / full | -0.1832 [-0.2507, -0.1241] | 0.0000 | yes |
| boundary_f1 | hfl/chinese-macbert-base / lora (r=4, qv) | hfl/chinese-roberta-wwm-ext / full | +0.1187 [+0.0513, +0.1935] | 0.0000 | yes |
| e2e_micro_f1 | hfl/chinese-macbert-base / lora (r=4, qv) | hfl/chinese-roberta-wwm-ext / lora (r=16, qv) | -0.0441 [-0.0709, -0.0186] | 0.0000 | yes |
| boundary_f1 | hfl/chinese-macbert-base / lora (r=4, qv) | hfl/chinese-roberta-wwm-ext / lora (r=16, qv) | -0.0843 [-0.1142, -0.0602] | 0.0000 | yes |
| e2e_micro_f1 | hfl/chinese-macbert-base / lora (r=4, qv) | hfl/chinese-roberta-wwm-ext / lora (r=4, qv) | -0.0187 [-0.0500, +0.0130] | 0.2580 | no |
| boundary_f1 | hfl/chinese-macbert-base / lora (r=4, qv) | hfl/chinese-roberta-wwm-ext / lora (r=4, qv) | -0.0458 [-0.0789, -0.0163] | 0.0020 | yes |
| e2e_micro_f1 | hfl/chinese-macbert-base / lora (r=4, qv) | hfl/chinese-roberta-wwm-ext / lora (r=8, qkvo_ffn) | -0.0992 [-0.1283, -0.0691] | 0.0000 | yes |
| boundary_f1 | hfl/chinese-macbert-base / lora (r=4, qv) | hfl/chinese-roberta-wwm-ext / lora (r=8, qkvo_ffn) | +0.0746 [+0.0210, +0.1350] | 0.0040 | yes |
| e2e_micro_f1 | hfl/chinese-macbert-base / lora (r=4, qv) | hfl/chinese-roberta-wwm-ext / lora (r=8, qv) | -0.0502 [-0.0756, -0.0239] | 0.0000 | yes |
| boundary_f1 | hfl/chinese-macbert-base / lora (r=4, qv) | hfl/chinese-roberta-wwm-ext / lora (r=8, qv) | -0.0881 [-0.1174, -0.0628] | 0.0000 | yes |
| e2e_micro_f1 | hfl/chinese-macbert-base / lora (r=4, qv) | hfl/rbt3 / full | -0.0522 [-0.0788, -0.0254] | 0.0000 | yes |
| boundary_f1 | hfl/chinese-macbert-base / lora (r=4, qv) | hfl/rbt3 / full | -0.0876 [-0.1135, -0.0626] | 0.0000 | yes |
| e2e_micro_f1 | hfl/chinese-macbert-base / lora (r=4, qv) | hfl/rbt3 / lora (r=16, qv) | +0.0359 [+0.0016, +0.0684] | 0.0420 | yes |
| boundary_f1 | hfl/chinese-macbert-base / lora (r=4, qv) | hfl/rbt3 / lora (r=16, qv) | +0.0665 [+0.0329, +0.1016] | 0.0000 | yes |
| e2e_micro_f1 | hfl/chinese-macbert-base / lora (r=4, qv) | hfl/rbt3 / lora (r=4, qv) | +0.2691 [+0.2117, +0.3238] | 0.0000 | yes |
| boundary_f1 | hfl/chinese-macbert-base / lora (r=4, qv) | hfl/rbt3 / lora (r=4, qv) | +0.3720 [+0.3214, +0.4223] | 0.0000 | yes |
| e2e_micro_f1 | hfl/chinese-macbert-base / lora (r=4, qv) | hfl/rbt3 / lora (r=8, qkvo_ffn) | -0.0561 [-0.0837, -0.0309] | 0.0000 | yes |
| boundary_f1 | hfl/chinese-macbert-base / lora (r=4, qv) | hfl/rbt3 / lora (r=8, qkvo_ffn) | -0.0976 [-0.1250, -0.0725] | 0.0000 | yes |
| e2e_micro_f1 | hfl/chinese-macbert-base / lora (r=4, qv) | hfl/rbt3 / lora (r=8, qv) | +0.1071 [+0.0534, +0.1605] | 0.0000 | yes |
| boundary_f1 | hfl/chinese-macbert-base / lora (r=4, qv) | hfl/rbt3 / lora (r=8, qv) | +0.1656 [+0.1176, +0.2149] | 0.0000 | yes |
| e2e_micro_f1 | hfl/chinese-macbert-base / lora (r=8, qkvo_ffn) | hfl/chinese-macbert-base / lora (r=8, qv) | +0.1590 [+0.0971, +0.2431] | 0.0000 | yes |
| boundary_f1 | hfl/chinese-macbert-base / lora (r=8, qkvo_ffn) | hfl/chinese-macbert-base / lora (r=8, qv) | -0.0782 [-0.1242, -0.0377] | 0.0000 | yes |
| e2e_micro_f1 | hfl/chinese-macbert-base / lora (r=8, qkvo_ffn) | hfl/chinese-roberta-wwm-ext / full | +0.0149 [-0.0052, +0.0402] | 0.1660 | no |
| boundary_f1 | hfl/chinese-macbert-base / lora (r=8, qkvo_ffn) | hfl/chinese-roberta-wwm-ext / full | +0.1143 [+0.0580, +0.1788] | 0.0000 | yes |
| e2e_micro_f1 | hfl/chinese-macbert-base / lora (r=8, qkvo_ffn) | hfl/chinese-roberta-wwm-ext / lora (r=16, qv) | +0.1540 [+0.0934, +0.2325] | 0.0000 | yes |
| boundary_f1 | hfl/chinese-macbert-base / lora (r=8, qkvo_ffn) | hfl/chinese-roberta-wwm-ext / lora (r=16, qv) | -0.0887 [-0.1406, -0.0472] | 0.0000 | yes |
| e2e_micro_f1 | hfl/chinese-macbert-base / lora (r=8, qkvo_ffn) | hfl/chinese-roberta-wwm-ext / lora (r=4, qv) | +0.1794 [+0.1254, +0.2546] | 0.0000 | yes |
| boundary_f1 | hfl/chinese-macbert-base / lora (r=8, qkvo_ffn) | hfl/chinese-roberta-wwm-ext / lora (r=4, qv) | -0.0502 [-0.1009, -0.0055] | 0.0300 | yes |
| e2e_micro_f1 | hfl/chinese-macbert-base / lora (r=8, qkvo_ffn) | hfl/chinese-roberta-wwm-ext / lora (r=8, qkvo_ffn) | +0.0989 [+0.0588, +0.1586] | 0.0000 | yes |
| boundary_f1 | hfl/chinese-macbert-base / lora (r=8, qkvo_ffn) | hfl/chinese-roberta-wwm-ext / lora (r=8, qkvo_ffn) | +0.0702 [+0.0212, +0.1177] | 0.0040 | yes |
| e2e_micro_f1 | hfl/chinese-macbert-base / lora (r=8, qkvo_ffn) | hfl/chinese-roberta-wwm-ext / lora (r=8, qv) | +0.1479 [+0.0857, +0.2272] | 0.0000 | yes |
| boundary_f1 | hfl/chinese-macbert-base / lora (r=8, qkvo_ffn) | hfl/chinese-roberta-wwm-ext / lora (r=8, qv) | -0.0925 [-0.1438, -0.0520] | 0.0000 | yes |
| e2e_micro_f1 | hfl/chinese-macbert-base / lora (r=8, qkvo_ffn) | hfl/rbt3 / full | +0.1459 [+0.0824, +0.2217] | 0.0000 | yes |
| boundary_f1 | hfl/chinese-macbert-base / lora (r=8, qkvo_ffn) | hfl/rbt3 / full | -0.0920 [-0.1406, -0.0533] | 0.0000 | yes |
| e2e_micro_f1 | hfl/chinese-macbert-base / lora (r=8, qkvo_ffn) | hfl/rbt3 / lora (r=16, qv) | +0.2340 [+0.1744, +0.3016] | 0.0000 | yes |
| boundary_f1 | hfl/chinese-macbert-base / lora (r=8, qkvo_ffn) | hfl/rbt3 / lora (r=16, qv) | +0.0621 [+0.0146, +0.1053] | 0.0060 | yes |
| e2e_micro_f1 | hfl/chinese-macbert-base / lora (r=8, qkvo_ffn) | hfl/rbt3 / lora (r=4, qv) | +0.4672 [+0.4224, +0.5192] | 0.0000 | yes |
| boundary_f1 | hfl/chinese-macbert-base / lora (r=8, qkvo_ffn) | hfl/rbt3 / lora (r=4, qv) | +0.3676 [+0.3113, +0.4318] | 0.0000 | yes |
| e2e_micro_f1 | hfl/chinese-macbert-base / lora (r=8, qkvo_ffn) | hfl/rbt3 / lora (r=8, qkvo_ffn) | +0.1420 [+0.0864, +0.2182] | 0.0000 | yes |
| boundary_f1 | hfl/chinese-macbert-base / lora (r=8, qkvo_ffn) | hfl/rbt3 / lora (r=8, qkvo_ffn) | -0.1020 [-0.1546, -0.0610] | 0.0000 | yes |
| e2e_micro_f1 | hfl/chinese-macbert-base / lora (r=8, qkvo_ffn) | hfl/rbt3 / lora (r=8, qv) | +0.3052 [+0.2472, +0.3715] | 0.0000 | yes |
| boundary_f1 | hfl/chinese-macbert-base / lora (r=8, qkvo_ffn) | hfl/rbt3 / lora (r=8, qv) | +0.1612 [+0.1036, +0.2187] | 0.0000 | yes |
| e2e_micro_f1 | hfl/chinese-macbert-base / lora (r=8, qv) | hfl/chinese-roberta-wwm-ext / full | -0.1440 [-0.2137, -0.0876] | 0.0000 | yes |
| boundary_f1 | hfl/chinese-macbert-base / lora (r=8, qv) | hfl/chinese-roberta-wwm-ext / full | +0.1925 [+0.1213, +0.2716] | 0.0000 | yes |
| e2e_micro_f1 | hfl/chinese-macbert-base / lora (r=8, qv) | hfl/chinese-roberta-wwm-ext / lora (r=16, qv) | -0.0050 [-0.0142, +0.0036] | 0.2300 | no |
| boundary_f1 | hfl/chinese-macbert-base / lora (r=8, qv) | hfl/chinese-roberta-wwm-ext / lora (r=16, qv) | -0.0105 [-0.0213, -0.0012] | 0.0260 | yes |
| e2e_micro_f1 | hfl/chinese-macbert-base / lora (r=8, qv) | hfl/chinese-roberta-wwm-ext / lora (r=4, qv) | +0.0204 [-0.0083, +0.0476] | 0.1800 | no |
| boundary_f1 | hfl/chinese-macbert-base / lora (r=8, qv) | hfl/chinese-roberta-wwm-ext / lora (r=4, qv) | +0.0280 [+0.0005, +0.0537] | 0.0500 | no |
| e2e_micro_f1 | hfl/chinese-macbert-base / lora (r=8, qv) | hfl/chinese-roberta-wwm-ext / lora (r=8, qkvo_ffn) | -0.0601 [-0.0902, -0.0338] | 0.0000 | yes |
| boundary_f1 | hfl/chinese-macbert-base / lora (r=8, qv) | hfl/chinese-roberta-wwm-ext / lora (r=8, qkvo_ffn) | +0.1484 [+0.0909, +0.2127] | 0.0000 | yes |
| e2e_micro_f1 | hfl/chinese-macbert-base / lora (r=8, qv) | hfl/chinese-roberta-wwm-ext / lora (r=8, qv) | -0.0111 [-0.0221, -0.0012] | 0.0260 | yes |
| boundary_f1 | hfl/chinese-macbert-base / lora (r=8, qv) | hfl/chinese-roberta-wwm-ext / lora (r=8, qv) | -0.0143 [-0.0276, -0.0032] | 0.0060 | yes |
| e2e_micro_f1 | hfl/chinese-macbert-base / lora (r=8, qv) | hfl/rbt3 / full | -0.0131 [-0.0241, -0.0028] | 0.0080 | yes |
| boundary_f1 | hfl/chinese-macbert-base / lora (r=8, qv) | hfl/rbt3 / full | -0.0138 [-0.0275, -0.0017] | 0.0240 | yes |
| e2e_micro_f1 | hfl/chinese-macbert-base / lora (r=8, qv) | hfl/rbt3 / lora (r=16, qv) | +0.0751 [+0.0386, +0.1108] | 0.0000 | yes |
| boundary_f1 | hfl/chinese-macbert-base / lora (r=8, qv) | hfl/rbt3 / lora (r=16, qv) | +0.1403 [+0.1049, +0.1820] | 0.0000 | yes |
| e2e_micro_f1 | hfl/chinese-macbert-base / lora (r=8, qv) | hfl/rbt3 / lora (r=4, qv) | +0.3082 [+0.2370, +0.3649] | 0.0000 | yes |
| boundary_f1 | hfl/chinese-macbert-base / lora (r=8, qv) | hfl/rbt3 / lora (r=4, qv) | +0.4458 [+0.3985, +0.4988] | 0.0000 | yes |
| e2e_micro_f1 | hfl/chinese-macbert-base / lora (r=8, qv) | hfl/rbt3 / lora (r=8, qkvo_ffn) | -0.0170 [-0.0297, -0.0045] | 0.0040 | yes |
| boundary_f1 | hfl/chinese-macbert-base / lora (r=8, qv) | hfl/rbt3 / lora (r=8, qkvo_ffn) | -0.0238 [-0.0402, -0.0114] | 0.0000 | yes |
| e2e_micro_f1 | hfl/chinese-macbert-base / lora (r=8, qv) | hfl/rbt3 / lora (r=8, qv) | +0.1463 [+0.0932, +0.2027] | 0.0000 | yes |
| boundary_f1 | hfl/chinese-macbert-base / lora (r=8, qv) | hfl/rbt3 / lora (r=8, qv) | +0.2394 [+0.1922, +0.2848] | 0.0000 | yes |
| e2e_micro_f1 | hfl/chinese-roberta-wwm-ext / full | hfl/chinese-roberta-wwm-ext / lora (r=16, qv) | +0.1391 [+0.0799, +0.2111] | 0.0000 | yes |
| boundary_f1 | hfl/chinese-roberta-wwm-ext / full | hfl/chinese-roberta-wwm-ext / lora (r=16, qv) | -0.2031 [-0.2806, -0.1279] | 0.0000 | yes |
| e2e_micro_f1 | hfl/chinese-roberta-wwm-ext / full | hfl/chinese-roberta-wwm-ext / lora (r=4, qv) | +0.1644 [+0.1043, +0.2332] | 0.0000 | yes |
| boundary_f1 | hfl/chinese-roberta-wwm-ext / full | hfl/chinese-roberta-wwm-ext / lora (r=4, qv) | -0.1646 [-0.2546, -0.0849] | 0.0000 | yes |
| e2e_micro_f1 | hfl/chinese-roberta-wwm-ext / full | hfl/chinese-roberta-wwm-ext / lora (r=8, qkvo_ffn) | +0.0840 [+0.0467, +0.1315] | 0.0000 | yes |
| boundary_f1 | hfl/chinese-roberta-wwm-ext / full | hfl/chinese-roberta-wwm-ext / lora (r=8, qkvo_ffn) | -0.0441 [-0.0841, -0.0122] | 0.0020 | yes |
| e2e_micro_f1 | hfl/chinese-roberta-wwm-ext / full | hfl/chinese-roberta-wwm-ext / lora (r=8, qv) | +0.1330 [+0.0762, +0.2053] | 0.0000 | yes |
| boundary_f1 | hfl/chinese-roberta-wwm-ext / full | hfl/chinese-roberta-wwm-ext / lora (r=8, qv) | -0.2068 [-0.2876, -0.1338] | 0.0000 | yes |
| e2e_micro_f1 | hfl/chinese-roberta-wwm-ext / full | hfl/rbt3 / full | +0.1310 [+0.0744, +0.1970] | 0.0000 | yes |
| boundary_f1 | hfl/chinese-roberta-wwm-ext / full | hfl/rbt3 / full | -0.2063 [-0.2818, -0.1393] | 0.0000 | yes |
| e2e_micro_f1 | hfl/chinese-roberta-wwm-ext / full | hfl/rbt3 / lora (r=16, qv) | +0.2191 [+0.1617, +0.2907] | 0.0000 | yes |
| boundary_f1 | hfl/chinese-roberta-wwm-ext / full | hfl/rbt3 / lora (r=16, qv) | -0.0522 [-0.1227, +0.0104] | 0.1040 | no |
| e2e_micro_f1 | hfl/chinese-roberta-wwm-ext / full | hfl/rbt3 / lora (r=4, qv) | +0.4523 [+0.4115, +0.5005] | 0.0000 | yes |
| boundary_f1 | hfl/chinese-roberta-wwm-ext / full | hfl/rbt3 / lora (r=4, qv) | +0.2533 [+0.1733, +0.3257] | 0.0000 | yes |
| e2e_micro_f1 | hfl/chinese-roberta-wwm-ext / full | hfl/rbt3 / lora (r=8, qkvo_ffn) | +0.1270 [+0.0719, +0.1946] | 0.0000 | yes |
| boundary_f1 | hfl/chinese-roberta-wwm-ext / full | hfl/rbt3 / lora (r=8, qkvo_ffn) | -0.2163 [-0.2936, -0.1397] | 0.0000 | yes |
| e2e_micro_f1 | hfl/chinese-roberta-wwm-ext / full | hfl/rbt3 / lora (r=8, qv) | +0.2903 [+0.2335, +0.3518] | 0.0000 | yes |
| boundary_f1 | hfl/chinese-roberta-wwm-ext / full | hfl/rbt3 / lora (r=8, qv) | +0.0469 [-0.0247, +0.1226] | 0.1960 | no |
| e2e_micro_f1 | hfl/chinese-roberta-wwm-ext / lora (r=16, qv) | hfl/chinese-roberta-wwm-ext / lora (r=4, qv) | +0.0254 [+0.0002, +0.0518] | 0.0500 | no |
| boundary_f1 | hfl/chinese-roberta-wwm-ext / lora (r=16, qv) | hfl/chinese-roberta-wwm-ext / lora (r=4, qv) | +0.0385 [+0.0133, +0.0639] | 0.0080 | yes |
| e2e_micro_f1 | hfl/chinese-roberta-wwm-ext / lora (r=16, qv) | hfl/chinese-roberta-wwm-ext / lora (r=8, qkvo_ffn) | -0.0551 [-0.0835, -0.0304] | 0.0000 | yes |
| boundary_f1 | hfl/chinese-roberta-wwm-ext / lora (r=16, qv) | hfl/chinese-roberta-wwm-ext / lora (r=8, qkvo_ffn) | +0.1590 [+0.1002, +0.2240] | 0.0000 | yes |
| e2e_micro_f1 | hfl/chinese-roberta-wwm-ext / lora (r=16, qv) | hfl/chinese-roberta-wwm-ext / lora (r=8, qv) | -0.0061 [-0.0121, +0.0004] | 0.0660 | no |
| boundary_f1 | hfl/chinese-roberta-wwm-ext / lora (r=16, qv) | hfl/chinese-roberta-wwm-ext / lora (r=8, qv) | -0.0038 [-0.0093, +0.0018] | 0.1920 | no |
| e2e_micro_f1 | hfl/chinese-roberta-wwm-ext / lora (r=16, qv) | hfl/rbt3 / full | -0.0081 [-0.0160, -0.0008] | 0.0320 | yes |
| boundary_f1 | hfl/chinese-roberta-wwm-ext / lora (r=16, qv) | hfl/rbt3 / full | -0.0033 [-0.0112, +0.0042] | 0.3980 | no |
| e2e_micro_f1 | hfl/chinese-roberta-wwm-ext / lora (r=16, qv) | hfl/rbt3 / lora (r=16, qv) | +0.0800 [+0.0488, +0.1168] | 0.0000 | yes |
| boundary_f1 | hfl/chinese-roberta-wwm-ext / lora (r=16, qv) | hfl/rbt3 / lora (r=16, qv) | +0.1508 [+0.1153, +0.1916] | 0.0000 | yes |
| e2e_micro_f1 | hfl/chinese-roberta-wwm-ext / lora (r=16, qv) | hfl/rbt3 / lora (r=4, qv) | +0.3132 [+0.2552, +0.3643] | 0.0000 | yes |
| boundary_f1 | hfl/chinese-roberta-wwm-ext / lora (r=16, qv) | hfl/rbt3 / lora (r=4, qv) | +0.4564 [+0.4074, +0.5089] | 0.0000 | yes |
| e2e_micro_f1 | hfl/chinese-roberta-wwm-ext / lora (r=16, qv) | hfl/rbt3 / lora (r=8, qkvo_ffn) | -0.0120 [-0.0202, -0.0051] | 0.0000 | yes |
| boundary_f1 | hfl/chinese-roberta-wwm-ext / lora (r=16, qv) | hfl/rbt3 / lora (r=8, qkvo_ffn) | -0.0133 [-0.0215, -0.0063] | 0.0000 | yes |
| e2e_micro_f1 | hfl/chinese-roberta-wwm-ext / lora (r=16, qv) | hfl/rbt3 / lora (r=8, qv) | +0.1512 [+0.0989, +0.2085] | 0.0000 | yes |
| boundary_f1 | hfl/chinese-roberta-wwm-ext / lora (r=16, qv) | hfl/rbt3 / lora (r=8, qv) | +0.2499 [+0.2033, +0.3007] | 0.0000 | yes |
| e2e_micro_f1 | hfl/chinese-roberta-wwm-ext / lora (r=4, qv) | hfl/chinese-roberta-wwm-ext / lora (r=8, qkvo_ffn) | -0.0805 [-0.1118, -0.0516] | 0.0000 | yes |
| boundary_f1 | hfl/chinese-roberta-wwm-ext / lora (r=4, qv) | hfl/chinese-roberta-wwm-ext / lora (r=8, qkvo_ffn) | +0.1205 [+0.0536, +0.1957] | 0.0000 | yes |
| e2e_micro_f1 | hfl/chinese-roberta-wwm-ext / lora (r=4, qv) | hfl/chinese-roberta-wwm-ext / lora (r=8, qv) | -0.0315 [-0.0543, -0.0095] | 0.0100 | yes |
| boundary_f1 | hfl/chinese-roberta-wwm-ext / lora (r=4, qv) | hfl/chinese-roberta-wwm-ext / lora (r=8, qv) | -0.0422 [-0.0673, -0.0204] | 0.0000 | yes |
| e2e_micro_f1 | hfl/chinese-roberta-wwm-ext / lora (r=4, qv) | hfl/rbt3 / full | -0.0334 [-0.0604, -0.0078] | 0.0100 | yes |
| boundary_f1 | hfl/chinese-roberta-wwm-ext / lora (r=4, qv) | hfl/rbt3 / full | -0.0417 [-0.0668, -0.0188] | 0.0000 | yes |
| e2e_micro_f1 | hfl/chinese-roberta-wwm-ext / lora (r=4, qv) | hfl/rbt3 / lora (r=16, qv) | +0.0547 [+0.0304, +0.0815] | 0.0000 | yes |
| boundary_f1 | hfl/chinese-roberta-wwm-ext / lora (r=4, qv) | hfl/rbt3 / lora (r=16, qv) | +0.1123 [+0.0784, +0.1469] | 0.0000 | yes |
| e2e_micro_f1 | hfl/chinese-roberta-wwm-ext / lora (r=4, qv) | hfl/rbt3 / lora (r=4, qv) | +0.2878 [+0.2361, +0.3373] | 0.0000 | yes |
| boundary_f1 | hfl/chinese-roberta-wwm-ext / lora (r=4, qv) | hfl/rbt3 / lora (r=4, qv) | +0.4179 [+0.3682, +0.4755] | 0.0000 | yes |
| e2e_micro_f1 | hfl/chinese-roberta-wwm-ext / lora (r=4, qv) | hfl/rbt3 / lora (r=8, qkvo_ffn) | -0.0374 [-0.0624, -0.0127] | 0.0080 | yes |
| boundary_f1 | hfl/chinese-roberta-wwm-ext / lora (r=4, qv) | hfl/rbt3 / lora (r=8, qkvo_ffn) | -0.0517 [-0.0760, -0.0296] | 0.0000 | yes |
| e2e_micro_f1 | hfl/chinese-roberta-wwm-ext / lora (r=4, qv) | hfl/rbt3 / lora (r=8, qv) | +0.1259 [+0.0800, +0.1696] | 0.0000 | yes |
| boundary_f1 | hfl/chinese-roberta-wwm-ext / lora (r=4, qv) | hfl/rbt3 / lora (r=8, qv) | +0.2115 [+0.1681, +0.2559] | 0.0000 | yes |
| e2e_micro_f1 | hfl/chinese-roberta-wwm-ext / lora (r=8, qkvo_ffn) | hfl/chinese-roberta-wwm-ext / lora (r=8, qv) | +0.0490 [+0.0254, +0.0759] | 0.0000 | yes |
| boundary_f1 | hfl/chinese-roberta-wwm-ext / lora (r=8, qkvo_ffn) | hfl/chinese-roberta-wwm-ext / lora (r=8, qv) | -0.1627 [-0.2317, -0.0966] | 0.0000 | yes |
| e2e_micro_f1 | hfl/chinese-roberta-wwm-ext / lora (r=8, qkvo_ffn) | hfl/rbt3 / full | +0.0470 [+0.0238, +0.0762] | 0.0000 | yes |
| boundary_f1 | hfl/chinese-roberta-wwm-ext / lora (r=8, qkvo_ffn) | hfl/rbt3 / full | -0.1622 [-0.2326, -0.1067] | 0.0000 | yes |
| e2e_micro_f1 | hfl/chinese-roberta-wwm-ext / lora (r=8, qkvo_ffn) | hfl/rbt3 / lora (r=16, qv) | +0.1351 [+0.1008, +0.1752] | 0.0000 | yes |
| boundary_f1 | hfl/chinese-roberta-wwm-ext / lora (r=8, qkvo_ffn) | hfl/rbt3 / lora (r=16, qv) | -0.0081 [-0.0640, +0.0491] | 0.8040 | no |
| e2e_micro_f1 | hfl/chinese-roberta-wwm-ext / lora (r=8, qkvo_ffn) | hfl/rbt3 / lora (r=4, qv) | +0.3683 [+0.3228, +0.4128] | 0.0000 | yes |
| boundary_f1 | hfl/chinese-roberta-wwm-ext / lora (r=8, qkvo_ffn) | hfl/rbt3 / lora (r=4, qv) | +0.2974 [+0.2275, +0.3640] | 0.0000 | yes |
| e2e_micro_f1 | hfl/chinese-roberta-wwm-ext / lora (r=8, qkvo_ffn) | hfl/rbt3 / lora (r=8, qkvo_ffn) | +0.0431 [+0.0193, +0.0675] | 0.0000 | yes |
| boundary_f1 | hfl/chinese-roberta-wwm-ext / lora (r=8, qkvo_ffn) | hfl/rbt3 / lora (r=8, qkvo_ffn) | -0.1722 [-0.2385, -0.1104] | 0.0000 | yes |
| e2e_micro_f1 | hfl/chinese-roberta-wwm-ext / lora (r=8, qkvo_ffn) | hfl/rbt3 / lora (r=8, qv) | +0.2063 [+0.1594, +0.2541] | 0.0000 | yes |
| boundary_f1 | hfl/chinese-roberta-wwm-ext / lora (r=8, qkvo_ffn) | hfl/rbt3 / lora (r=8, qv) | +0.0910 [+0.0219, +0.1566] | 0.0100 | yes |
| e2e_micro_f1 | hfl/chinese-roberta-wwm-ext / lora (r=8, qv) | hfl/rbt3 / full | -0.0020 [-0.0107, +0.0059] | 0.6100 | no |
| boundary_f1 | hfl/chinese-roberta-wwm-ext / lora (r=8, qv) | hfl/rbt3 / full | +0.0005 [-0.0080, +0.0081] | 0.9220 | no |
| e2e_micro_f1 | hfl/chinese-roberta-wwm-ext / lora (r=8, qv) | hfl/rbt3 / lora (r=16, qv) | +0.0861 [+0.0533, +0.1191] | 0.0000 | yes |
| boundary_f1 | hfl/chinese-roberta-wwm-ext / lora (r=8, qv) | hfl/rbt3 / lora (r=16, qv) | +0.1546 [+0.1198, +0.1979] | 0.0000 | yes |
| e2e_micro_f1 | hfl/chinese-roberta-wwm-ext / lora (r=8, qv) | hfl/rbt3 / lora (r=4, qv) | +0.3193 [+0.2614, +0.3730] | 0.0000 | yes |
| boundary_f1 | hfl/chinese-roberta-wwm-ext / lora (r=8, qv) | hfl/rbt3 / lora (r=4, qv) | +0.4601 [+0.4079, +0.5140] | 0.0000 | yes |
| e2e_micro_f1 | hfl/chinese-roberta-wwm-ext / lora (r=8, qv) | hfl/rbt3 / lora (r=8, qkvo_ffn) | -0.0059 [-0.0149, +0.0011] | 0.1080 | no |
| boundary_f1 | hfl/chinese-roberta-wwm-ext / lora (r=8, qv) | hfl/rbt3 / lora (r=8, qkvo_ffn) | -0.0095 [-0.0178, -0.0034] | 0.0000 | yes |
| e2e_micro_f1 | hfl/chinese-roberta-wwm-ext / lora (r=8, qv) | hfl/rbt3 / lora (r=8, qv) | +0.1573 [+0.0995, +0.2060] | 0.0000 | yes |
| boundary_f1 | hfl/chinese-roberta-wwm-ext / lora (r=8, qv) | hfl/rbt3 / lora (r=8, qv) | +0.2537 [+0.2039, +0.3056] | 0.0000 | yes |
| e2e_micro_f1 | hfl/rbt3 / full | hfl/rbt3 / lora (r=16, qv) | +0.0881 [+0.0573, +0.1238] | 0.0000 | yes |
| boundary_f1 | hfl/rbt3 / full | hfl/rbt3 / lora (r=16, qv) | +0.1541 [+0.1229, +0.1931] | 0.0000 | yes |
| e2e_micro_f1 | hfl/rbt3 / full | hfl/rbt3 / lora (r=4, qv) | +0.3213 [+0.2572, +0.3741] | 0.0000 | yes |
| boundary_f1 | hfl/rbt3 / full | hfl/rbt3 / lora (r=4, qv) | +0.4596 [+0.4155, +0.5085] | 0.0000 | yes |
| e2e_micro_f1 | hfl/rbt3 / full | hfl/rbt3 / lora (r=8, qkvo_ffn) | -0.0039 [-0.0097, +0.0018] | 0.1940 | no |
| boundary_f1 | hfl/rbt3 / full | hfl/rbt3 / lora (r=8, qkvo_ffn) | -0.0100 [-0.0169, -0.0047] | 0.0000 | yes |
| e2e_micro_f1 | hfl/rbt3 / full | hfl/rbt3 / lora (r=8, qv) | +0.1593 [+0.1064, +0.2110] | 0.0000 | yes |
| boundary_f1 | hfl/rbt3 / full | hfl/rbt3 / lora (r=8, qv) | +0.2532 [+0.2102, +0.3029] | 0.0000 | yes |
| e2e_micro_f1 | hfl/rbt3 / lora (r=16, qv) | hfl/rbt3 / lora (r=4, qv) | +0.2332 [+0.1854, +0.2797] | 0.0000 | yes |
| boundary_f1 | hfl/rbt3 / lora (r=16, qv) | hfl/rbt3 / lora (r=4, qv) | +0.3055 [+0.2544, +0.3587] | 0.0000 | yes |
| e2e_micro_f1 | hfl/rbt3 / lora (r=16, qv) | hfl/rbt3 / lora (r=8, qkvo_ffn) | -0.0921 [-0.1276, -0.0624] | 0.0000 | yes |
| boundary_f1 | hfl/rbt3 / lora (r=16, qv) | hfl/rbt3 / lora (r=8, qkvo_ffn) | -0.1641 [-0.2038, -0.1298] | 0.0000 | yes |
| e2e_micro_f1 | hfl/rbt3 / lora (r=16, qv) | hfl/rbt3 / lora (r=8, qv) | +0.0712 [+0.0360, +0.1101] | 0.0000 | yes |
| boundary_f1 | hfl/rbt3 / lora (r=16, qv) | hfl/rbt3 / lora (r=8, qv) | +0.0991 [+0.0580, +0.1407] | 0.0000 | yes |
| e2e_micro_f1 | hfl/rbt3 / lora (r=4, qv) | hfl/rbt3 / lora (r=8, qkvo_ffn) | -0.3252 [-0.3796, -0.2650] | 0.0000 | yes |
| boundary_f1 | hfl/rbt3 / lora (r=4, qv) | hfl/rbt3 / lora (r=8, qkvo_ffn) | -0.4696 [-0.5224, -0.4181] | 0.0000 | yes |
| e2e_micro_f1 | hfl/rbt3 / lora (r=4, qv) | hfl/rbt3 / lora (r=8, qv) | -0.1620 [-0.1990, -0.1234] | 0.0000 | yes |
| boundary_f1 | hfl/rbt3 / lora (r=4, qv) | hfl/rbt3 / lora (r=8, qv) | -0.2064 [-0.2392, -0.1729] | 0.0000 | yes |
| e2e_micro_f1 | hfl/rbt3 / lora (r=8, qkvo_ffn) | hfl/rbt3 / lora (r=8, qv) | +0.1633 [+0.1124, +0.2137] | 0.0000 | yes |
| boundary_f1 | hfl/rbt3 / lora (r=8, qkvo_ffn) | hfl/rbt3 / lora (r=8, qv) | +0.2632 [+0.2138, +0.3131] | 0.0000 | yes |
