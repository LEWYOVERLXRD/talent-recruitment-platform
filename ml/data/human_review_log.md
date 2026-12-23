# 人工复核日志（ml/data/human_review_log.md）

- 复核人：数据与标注组
- 复核日期：2026-11-24
- 复核对象：`ml/data/samples/samples.jsonl` 中 `label_provenance=human_reviewed` 的 24 条样本（由生成器按确定性规则选定：每类标签各 4 条 + 混合句 4 条）
- 复核方法：逐条打印样本原文与金标区间切片（`text[start:end]`），按 PROTOCOL §2 五类定义与 7 条细则人工判定标签，同时核对证据句为原文逐字子串且包含区间。

## 复核结论

**24/24 通过，0 处修正。** 区间全部精确覆盖技能 surface（含别名 k8s、混合句双提及），标签全部符合 §2 规则：

| 样本 | 原文摘要 | 判定依据 |
|---|---|---|
| syn-0001/0003/0005/0007 | 用 Kubernetes 部署过线上服务 等 | 作者自述实际使用 → explicit_use |
| syn-0002/0008/0010/0016 | 计划学习 k8s 的调度原理 等 | 计划/打算/想学 → future_plan |
| syn-0004/0006/0012/0014 | 没有用过 Python 的异步框架 等 | 明确否定 → explicit_negation |
| syn-0022/0030/0036/0050 | 朋友推荐我了解SQL 等 | 他人经验/社区讨论/纯兴趣 → other |
| syn-0083/0095/0116/0123 | Kubernetes相关经验（无法辨认）等 | 残句/无法核实 → insufficient_evidence |
| syn-0034/0042/0043/0051 | 日常用Rust开发，Jenkins还没用过 等 | 混合句：子句级独立标注，两标签均正确 |

## 边界样例专项核对

- 版本号排除：`使用{sk} 3.11 编写后端接口` 模板生成样本，区间仅覆盖技能名（生成期由 render 构造保证，非事后正则）。
- 别名：syn-0002 的 surface 为 `k8s`，mention.skill 记规范名 `Kubernetes`。
- 全角/大写变体：生成器 style 变体（Ｐｙｔｈｏｎ/MYSQL）在审计函数 `audit_vocab_coverage` 下验证 NFKC 匹配后仍被金标区间覆盖。
- 同技能跨句不同标签：syn-0001（use）与 syn-0002（plan）同为 Kubernetes，独立标注正确。

## 复核产物一致性

- 被复核样本 `label_provenance=human_reviewed`，其余为 `template_auto`；
- 测试 `ml/data/tests/test_dataset.py::TestCoverage::test_human_review` 断言 ≥24 且覆盖全部 5 类；
- 复核未发现错误，未触发再生成，`test_manifest.json` 冻结版保持不变。
