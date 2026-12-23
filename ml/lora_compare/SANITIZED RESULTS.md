# RESULTS.md — LoRA 对照实验（ml/lora_compare，纯 CPU）

> 说明：本文件为从原始训练实验报告脱敏迁移的版本，已移除内部执行者名称、本机环境细节与绝对路径；结果数值与冻结挑战集保持原样。

- 执行方：实验执行组；验收：实验验收组
- 日期：2026-11-25
- 预注册协议：`ml/lora_compare/PROTOCOL_LORA.md` v1.0.1（挑战集生成前冻结；本报告未触发任何规则/超参修改）
- 环境：Windows / Python 3.14.5 / torch 2.15.0+cpu / transformers 5.24.0；**纯 CPU，显存指标不适用**

## 1. 结论

挑战测试集（39 文档 / 45 金标提及，五类标签 10/10/10/10/5，家族级模板隔离，哈希冻结）：

| 系统 | e2e micro F1 | 否定/计划误报（分子/分母） | 明确使用召回（分子/分母） | 实际更新参数 | 检查点大小 | 训练耗时 | 回读一致 |
|---|---|---|---|---|---|---|---|
| A 词典基线（规则零改动） | 0.3333 | **15/20（75%）** | 10/10 | 0 | 0 B | 0 s | — |
| FULL 全量微调 | 0.5111 | 3/20（15%） | 10/10 | 38,482,952 | 153,952,176 B（146.8 MB） | 72.9 s | ✅ |
| LORA 冻结基座 | **0.5556** | 4/20（20%） | 10/10 | **79,880** | **325,363 B（317.8 KB）** | **41.2 s** | ✅ |

- LoRA 用 **1/482 的可训练参数、1/473 的检查点体积、约 57% 的训练耗时**，在挑战测试集上取得与全量微调相当（略高 +0.0445）的端到端 F1；两系统边界 F1 完全相同（0.9778），差距全部来自语境分类（金标片段 accuracy：LORA 0.5556 vs FULL 0.5111）。
- 词典基线的边界完美（1.0000，词典与模板设计同源），但语境规则被条件否定/团队归属句式击穿（e2e 0.3333、误报 75%）——挑战集设计目的达成，**未据此修改任何规则**。
- 交叉参考（父测试集，单句模板）：FULL 0.9720 vs LORA 0.9259——全量在训练分布内略优，LoRA 在结构迁移上略优；样本量小，差异不具显著性（见局限）。

## 2. 公平性保障（逐条核验）

- 同一固定基座：hfl/rbt3 本地缓存（快照 `0aa0527f…bf75c`，与父实验同一底座）；LoRA 冻结基座仅训练 LoRA(r=8,α=16, 6 个 attention query/value 投影) + 双任务头。
- 同一训练数据（父 train 237 ∪ 挑战 train 56 = 293 行）、同一验证集（父 dev 50 ∪ 挑战 dev 33 = 83 行）、同一验证策略（dev e2e F1 最大者入选，`ml.evaluation.metrics.compute_e2e_f1` 父实现零改动）、同一种子（42，含同批序 `seed*1000+epoch`）。
- 超参仅 lr 不同（预注册：FULL 3e-5 沿用父实验、LORA 1e-3 为 LoRA 惯例），epochs=5/batch=8/max_len=160/AdamW 完全一致。
- 挑战测试集在生成后冻结（`CHALLENGE_MANIFEST.json` 逐行 sha256），未用于任何调参；两模型均为单次运行。

## 3. 训练曲线（dev e2e F1，模型选择依据）

| epoch | FULL loss / dev F1 | LORA loss / dev F1 |
|---|---|---|
| 1 | 1.826 / 0.2835 | 1.796 / 0.3611 |
| 2 | 0.807 / 0.5987 | 0.738 / 0.5856 |
| 3 | 0.268 / 0.7168 | 0.219 / 0.7104 |
| 4 | 0.121 / **0.7978**（入选） | 0.096 / **0.8242**（入选） |
| 5 | 0.066 / 0.7640 | 0.068 / 0.7624 |

（两系统均在 epoch 4 达峰、epoch 5 轻微过拟合；dev 曲线形态一致，说明差异非训练动态所致。）

## 4. 回读一致性验收

- FULL：`full_ckpt/model.pt`（153,952,176 B）重载 → 挑战测试集重推理，45 条预测记录（doc_id/skill/start/end/label）与训练期最优模型**逐条一致**。
- LORA：`ml/artifacts/lora_rbt3/adapter.pt`（325,363 B，16 个张量）重载（固定基座重建 + 适配器加载，键集严格校验）→ 同口径**逐条一致**。

## 5. 真实失败与修正记录（如实）

1. **预注册设计-实现不符（生成期修正，v1.0→v1.0.1）**：v1.0 声明"多句文档"，初版实现仅 4% 文档为多句；在未训练、未查看任何测试结果前修正 6 个模板为两句结构（多句占比 27%），已在协议变更记录中留痕。
2. **LoRA 首跑回读断言崩溃**：`load_adapter` 的键集断言误把 strict=False 返回的合法 missing（全部冻结基座键）当作错误，训练完成后在回读验收处崩溃（检查点已保存、指标未写出）。修正断言逻辑后整体重跑（同种子确定性），结果如上；首跑训练数值与重跑一致（dev 峰值同为 epoch 4）。
3. `run_experiment.py` 首次运行因 `parse_args(argv=None)` 笔误报 TypeError，修正后正常（未产生任何结果影响）。

## 6. 局限

- 挑战集仍为合成模板（可枚举），测试家族与训练家族隔离但类别结构同源；模板腔与真实简历差距未度量。
- 测试集仅 45 条提及，±1 条预测即引起 ~2 个百分点 F1 变动；FULL 与 LORA 的 0.0445 差距**不能**视为显著，应理解为"相当"。
- 单种子单次运行，无置信区间；否定/计划误报分母 20，分子差（3 vs 4）为单条样本差异。
- LoRA 目标只覆盖 attention query/value（未含 FFN），r=8/α=16 未调优（预注册固定）；更优配置可能存在但违反"不调参"承诺。
- 词典基线的规则与挑战句式天然错配（设计使然），其结果不代表规则方法上限。

## 7. 样本、模型版本与依赖

- 基座：hfl/rbt3（apache-2.0，本地缓存快照 `0aa0527ff4170f29e1dfd3eb6ef60dc67e1bf75c`，7 文件 sha256 与本实验记录一致）
- 挑战集：`ml/lora_compare/challenge/`（seed=4242，128 文档/144 提及，split 56/33/39，逐行 sha256 见 `CHALLENGE_MANIFEST.json`）
- 父数据：`ml/data/samples/samples.jsonl`（seed=42，339 句）与其冻结切分，均只读复用
- 词表：`ml/data/skill_vocab.json`（43 技能含别名），只读复用
- 评测：`ml/evaluation/metrics.py`（父实现零改动）

## 8. 复跑命令（仓库根目录）

```powershell
$env:PYTHONIOENCODING='utf-8'
# 1) 挑战集生成（确定性；含冻结清单）
python -m ml.lora_compare.make_challenge_set
python -m pytest ml/lora_compare/test_challenge.py -q        # 10 项验证全绿
# 2) 词典基线（父代码零改动）
python ml/lora_compare/run_dict.py
# 3) 全量微调 / LoRA（同数据同种子）
python ml/lora_compare/run_experiment.py --system full --seed 42
python ml/lora_compare/run_experiment.py --system lora --seed 42
# 4) 汇总（机器可读 results.json + markdown 表）
python ml/lora_compare/collect_results.py
```

## 9. 交付物

| 路径 | 内容 |
|---|---|
| `ml/lora_compare/PROTOCOL_LORA.md` | 预注册协议 v1.0.1（含变更记录） |
| `ml/lora_compare/challenge/` | 挑战集 + 切分 + 冻结清单（哈希） |
| `ml/lora_compare/test_challenge.py` | 10 项验证测试 |
| `ml/lora_compare/lora_model.py` | LoRA 封装/冻结/适配器存取 |
| `ml/lora_compare/run_experiment.py` / `run_dict.py` / `collect_results.py` | 三系统入口与汇总 |
| `ml/artifacts/lora_rbt3/adapter.pt` | LoRA 适配器（轻量 317.8 KB，已入库；sha256 见 `SHA256SUMS.txt`） |
| `ml/lora_compare/artifacts/full_ckpt/model.pt` | 全量检查点（约 146.8 MB；因体积/许可原因**不入库**，仅记录训练与回读结果） |
| `ml/lora_compare/artifacts/results_{A_dict,full,lora}.json` / `results.json` | 机器可读结果 |
| `ml/lora_compare/artifacts/pred_*_challenge.jsonl` | 预测记录（§7 格式） |
