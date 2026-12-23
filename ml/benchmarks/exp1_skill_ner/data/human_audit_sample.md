# resume_skill_v2 人工抽检样本 (human_audit_sample)
> 本文件由 `gen_dataset.py` 确定性生成，固定 seed，用于人工抽检复核标注质量。
> 抽检要点：1) 实体边界是否完整准确；2) 语境标签是否符合定义（explicit_use / team_other / negation / learning_plan / no_skill）；3) 无技能干扰段是否确实不含技能实体。
请审计员在“复核结论”列填写 `通过` 或 `需修正`，并备注原因。

## 标签定义

- `explicit_use`: 本人明确在生产/项目中实际使用该技能
- `team_other`: 技能由团队/其他同事负责，非本人职责
- `negation`: 未在生产使用 / 仅了解概念 / 仅课堂练习
- `learning_plan`: 学习计划 / 打算学习 / 正在自学，尚未实际使用
- `no_skill`: 无技能干扰段（应无任何实体）

## train 集抽检样本

### 样本 1: `e1_train_0002`

- split: `train` | family: `fam_01` | theme: `在线支付` | style: `long_paragraph` | context_label: `explicit_use` | sentences: 2

原文：

> 在支付清结算系统中，我用 Hive 实现了数据同步与任务调度，保障系统稳定运行。实习期间我在支付清结算系统使用 GraphQL 开发了多个功能模块，获得导师认可。
>

标注实体：

| # | start | end | text | skill | label |
| --- | --- | --- | --- | --- | --- |
| 1 | 13 | 17 | `Hive` | `hive` | `explicit_use` |
| 2 | 56 | 63 | `GraphQL` | `graphql` | `explicit_use` |

| 复核结论 | 备注 |
| --- | --- |
|  |  |

### 样本 2: `e1_train_0010`

- split: `train` | family: `fam_00` | theme: `电商` | style: `team_scope` | context_label: `team_other` | sentences: 2

原文：

> 订单履约平台中 Git、FastAPI 均由团队其他成员负责，我承担 Elasticsearch 模块。
>
> 这段经历让我对软件工程流程有了更深入的理解。
>

标注实体：

| # | start | end | text | skill | label |
| --- | --- | --- | --- | --- | --- |
| 1 | 8 | 11 | `Git` | `git` | `team_other` |
| 2 | 12 | 19 | `FastAPI` | `fastapi` | `team_other` |
| 3 | 35 | 48 | `Elasticsearch` | `elasticsearch` | `explicit_use` |

| 复核结论 | 备注 |
| --- | --- |
|  |  |

### 样本 3: `e1_train_0001`

- split: `train` | family: `fam_00` | theme: `电商` | style: `compound_negation` | context_label: `negation` | sentences: 2

原文：

> 对 Git 和 Docker 只有课程层面的了解，没有真实项目经验。
>
> 项目上线后运行稳定，得到业务方认可。
>

标注实体：

| # | start | end | text | skill | label |
| --- | --- | --- | --- | --- | --- |
| 1 | 2 | 5 | `Git` | `git` | `negation` |
| 2 | 8 | 14 | `Docker` | `docker` | `negation` |

| 复核结论 | 备注 |
| --- | --- |
|  |  |

### 样本 4: `e1_train_0005`

- split: `train` | family: `fam_04` | theme: `搜索引擎` | style: `learning_plan` | context_label: `learning_plan` | sentences: 2

原文：

> 下一步计划系统学习 Nginx 与 React，并在后续项目中尝试实践。
>
> 这段经历让我对软件工程流程有了更深入的理解。
>

标注实体：

| # | start | end | text | skill | label |
| --- | --- | --- | --- | --- | --- |
| 1 | 10 | 15 | `Nginx` | `nginx` | `learning_plan` |
| 2 | 18 | 23 | `React` | `react` | `learning_plan` |

| 复核结论 | 备注 |
| --- | --- |
|  |  |

### 样本 5: `e1_train_0004`

- split: `train` | family: `fam_03` | theme: `内容推荐` | style: `no_skill_distractor` | context_label: `no_skill` | sentences: 4

原文：

> 爱好阅读与跑步，保持规律作息，注重自我管理。
>
> 在校期间担任学生社团负责人，组织过多次校园活动。
>
> 曾获校级奖学金，熟悉办公软件与文档写作。
>
> 求职意向：内容推荐相关岗位，期待长期发展（样本编号 03-0004）。
>

标注实体：

（无实体）

| 复核结论 | 备注 |
| --- | --- |
|  |  |


## dev 集抽检样本

### 样本 6: `e1_dev_0001`

- split: `dev` | family: `fam_09` | theme: `游戏服务` | style: `mixed_alias` | context_label: `explicit_use` | sentences: 5

原文：

> 本人主导游戏排行榜服务的技术选型，最终采用 Elasticsearch 落地核心链路。
>
> 在游戏排行榜服务中，我用 JS 实现了数据同步与任务调度，保障系统稳定运行。
>
> 在游戏排行榜服务的生产环境中，本人长期维护 Hive 相关的服务并处理线上问题。
>
> 本人有 11 个月 的 Git 实战经验，曾将其应用于游戏排行榜服务的生产环境。
>
> 实习期间我在游戏排行榜服务使用 Java 开发了多个功能模块，获得导师认可。
>

标注实体：

| # | start | end | text | skill | label |
| --- | --- | --- | --- | --- | --- |
| 1 | 22 | 35 | `Elasticsearch` | `elasticsearch` | `explicit_use` |
| 2 | 57 | 59 | `JS` | `javascript` | `explicit_use` |
| 3 | 105 | 109 | `Hive` | `hive` | `explicit_use` |
| 4 | 136 | 139 | `Git` | `git` | `explicit_use` |
| 5 | 181 | 185 | `Java` | `java` | `explicit_use` |

| 复核结论 | 备注 |
| --- | --- |
|  |  |

### 样本 7: `e1_dev_0007`

- split: `dev` | family: `fam_11` | theme: `社交社区` | style: `team_scope` | context_label: `team_other` | sentences: 2

原文：

> 动态流服务的 LoRA 选型由其他成员完成，本人负责 Kafka 的开发与维护。
>
> 这段经历让我对软件工程流程有了更深入的理解。
>

标注实体：

| # | start | end | text | skill | label |
| --- | --- | --- | --- | --- | --- |
| 1 | 7 | 11 | `LoRA` | `lora` | `team_other` |
| 2 | 27 | 32 | `Kafka` | `kafka` | `explicit_use` |

| 复核结论 | 备注 |
| --- | --- |
|  |  |

### 样本 8: `e1_dev_0004`

- split: `dev` | family: `fam_12` | theme: `物联网` | style: `compound_negation` | context_label: `negation` | sentences: 2

原文：

> 关于 Node.js，本人只阅读过文档，没有实际开发经验。
>
> 本人未在生产使用 Pandas，目前仅停留在概念了解阶段。
>

标注实体：

| # | start | end | text | skill | label |
| --- | --- | --- | --- | --- | --- |
| 1 | 3 | 10 | `Node.js` | `nodejs` | `negation` |
| 2 | 39 | 45 | `Pandas` | `pandas` | `negation` |

| 复核结论 | 备注 |
| --- | --- |
|  |  |

### 样本 9: `e1_dev_0003`

- split: `dev` | family: `fam_11` | theme: `社交社区` | style: `learning_plan` | context_label: `learning_plan` | sentences: 2

原文：

> 近期打算学习 Kubernetes，希望后续能应用到工作中。
>
> 下一步计划系统学习 Kafka，并在动态流服务中尝试实践。
>

标注实体：

| # | start | end | text | skill | label |
| --- | --- | --- | --- | --- | --- |
| 1 | 7 | 17 | `Kubernetes` | `kubernetes` | `learning_plan` |
| 2 | 41 | 46 | `Kafka` | `kafka` | `learning_plan` |

| 复核结论 | 备注 |
| --- | --- |
|  |  |

### 样本 10: `e1_dev_0012`

- split: `dev` | family: `fam_12` | theme: `物联网` | style: `no_skill_distractor` | context_label: `no_skill` | sentences: 4

原文：

> 爱好阅读与跑步，保持规律作息，注重自我管理。
>
> 积极参与志愿服务，获得校级优秀志愿者称号。
>
> 曾获校级奖学金，熟悉办公软件与文档写作。
>
> 求职意向：物联网相关岗位，期待长期发展（样本编号 12-0012）。
>

标注实体：

（无实体）

| 复核结论 | 备注 |
| --- | --- |
|  |  |


## test 集抽检样本

### 样本 11: `e1_test_0004`

- split: `test` | family: `fam_16` | theme: `地图出行` | style: `standard` | context_label: `explicit_use` | sentences: 3

原文：

> 在路径规划服务的迭代中，本人独立完成 Elasticsearch 模块的编码、测试与部署。
>
> 我基于 FastAPI 搭建了路径规划服务的服务端架构，主导了从需求分析到上线的全流程。
>
> 本人参与路径规划服务从零到一建设，独立承担 YOLO 的开发任务。
>

标注实体：

| # | start | end | text | skill | label |
| --- | --- | --- | --- | --- | --- |
| 1 | 19 | 32 | `Elasticsearch` | `elasticsearch` | `explicit_use` |
| 2 | 50 | 57 | `FastAPI` | `fastapi` | `explicit_use` |
| 3 | 113 | 117 | `YOLO` | `yolo` | `explicit_use` |

| 复核结论 | 备注 |
| --- | --- |
|  |  |

### 样本 12: `e1_test_0006`

- split: `test` | family: `fam_13` | theme: `音视频` | style: `mixed_alias` | context_label: `explicit_use` | sentences: 4

原文：

> 我曾用 Pandas 重构了短视频转码服务的旧模块，接口响应明显提升，日均转码 1 万条视频。
>
> 本人有 6 个月 的 torch 实战经验，曾将其应用于短视频转码服务的生产环境。
>
> 在短视频转码服务的生产环境中，本人长期维护 SpringBoot 相关的服务并处理线上问题。
>
> 本人使用 Python 完成了短视频转码服务的核心功能，并持续优化性能，日均转码 1 万条视频。
>

标注实体：

| # | start | end | text | skill | label |
| --- | --- | --- | --- | --- | --- |
| 1 | 4 | 10 | `Pandas` | `pandas` | `explicit_use` |
| 2 | 59 | 64 | `torch` | `pytorch` | `explicit_use` |
| 3 | 112 | 122 | `SpringBoot` | `springboot` | `explicit_use` |
| 4 | 142 | 148 | `Python` | `python` | `explicit_use` |

| 复核结论 | 备注 |
| --- | --- |
|  |  |

### 样本 13: `e1_test_0001`

- split: `test` | family: `fam_13` | theme: `音视频` | style: `team_scope` | context_label: `team_other` | sentences: 2

原文：

> 短视频转码服务的 React 选型由其他成员完成，本人负责 Spark 的开发与维护。
>
> 项目上线后运行稳定，得到业务方认可。
>

标注实体：

| # | start | end | text | skill | label |
| --- | --- | --- | --- | --- | --- |
| 1 | 9 | 14 | `React` | `react` | `team_other` |
| 2 | 30 | 35 | `Spark` | `spark` | `explicit_use` |

| 复核结论 | 备注 |
| --- | --- |
|  |  |

### 样本 14: `e1_test_0009`

- split: `test` | family: `fam_16` | theme: `地图出行` | style: `team_scope` | context_label: `team_other` | sentences: 2

原文：

> 路径规划服务中 Webpack、YOLO 均由团队其他成员负责，我承担 Flink 模块。
>
> 项目上线后运行稳定，得到业务方认可。
>

标注实体：

| # | start | end | text | skill | label |
| --- | --- | --- | --- | --- | --- |
| 1 | 8 | 15 | `Webpack` | `webpack` | `team_other` |
| 2 | 16 | 20 | `YOLO` | `yolo` | `team_other` |
| 3 | 36 | 41 | `Flink` | `flink` | `explicit_use` |

| 复核结论 | 备注 |
| --- | --- |
|  |  |

### 样本 15: `e1_test_0005`

- split: `test` | family: `fam_17` | theme: `内容审核` | style: `compound_negation` | context_label: `negation` | sentences: 2

原文：

> 对 Elasticsearch 只有理论学习，没有真实项目落地经验。
>
> 关于 Golang，本人只阅读过文档，没有实际开发经验。
>

标注实体：

| # | start | end | text | skill | label |
| --- | --- | --- | --- | --- | --- |
| 1 | 2 | 15 | `Elasticsearch` | `elasticsearch` | `negation` |
| 2 | 38 | 44 | `Golang` | `golang` | `negation` |

| 复核结论 | 备注 |
| --- | --- |
|  |  |

### 样本 16: `e1_test_0018`

- split: `test` | family: `fam_15` | theme: `招聘求职` | style: `compound_negation` | context_label: `negation` | sentences: 2

原文：

> 本人未在生产使用 C++ 或 TensorFlow，目前均停留在概念了解阶段。
>
> 这段经历提升了我的工程实践能力。
>

标注实体：

| # | start | end | text | skill | label |
| --- | --- | --- | --- | --- | --- |
| 1 | 9 | 12 | `C++` | `cpp` | `negation` |
| 2 | 15 | 25 | `TensorFlow` | `tensorflow` | `negation` |

| 复核结论 | 备注 |
| --- | --- |
|  |  |

### 样本 17: `e1_test_0003`

- split: `test` | family: `fam_15` | theme: `招聘求职` | style: `learning_plan` | context_label: `learning_plan` | sentences: 2

原文：

> 近期打算学习 YOLO、TensorFlow，希望后续能应用到实际工作。
>
> 这段经历提升了我的工程实践能力。
>

标注实体：

| # | start | end | text | skill | label |
| --- | --- | --- | --- | --- | --- |
| 1 | 7 | 11 | `YOLO` | `yolo` | `learning_plan` |
| 2 | 12 | 22 | `TensorFlow` | `tensorflow` | `learning_plan` |

| 复核结论 | 备注 |
| --- | --- |
|  |  |

### 样本 18: `e1_test_0021`

- split: `test` | family: `fam_13` | theme: `音视频` | style: `learning_plan` | context_label: `learning_plan` | sentences: 2

原文：

> 正在制定学习计划，准备深入学习 TensorFlow 与相关生态。
>
> 计划在毕业前掌握 Spring Boot，暂时没有实际使用经验。
>

标注实体：

| # | start | end | text | skill | label |
| --- | --- | --- | --- | --- | --- |
| 1 | 16 | 26 | `TensorFlow` | `tensorflow` | `learning_plan` |
| 2 | 43 | 54 | `Spring Boot` | `springboot` | `learning_plan` |

| 复核结论 | 备注 |
| --- | --- |
|  |  |

### 样本 19: `e1_test_0002`

- split: `test` | family: `fam_14` | theme: `财务报销` | style: `no_skill_distractor` | context_label: `no_skill` | sentences: 4

原文：

> 工作认真负责，能够承受一定压力，学习能力强。
>
> 在校期间担任学生社团负责人，组织过多次校园活动。
>
> 做事细致有条理，善于总结复盘，乐于分享经验。
>
> 求职意向：财务报销相关岗位，期待长期发展（样本编号 14-0002）。
>

标注实体：

（无实体）

| 复核结论 | 备注 |
| --- | --- |
|  |  |

### 样本 20: `e1_test_0014`

- split: `test` | family: `fam_16` | theme: `地图出行` | style: `no_skill_distractor` | context_label: `no_skill` | sentences: 3

原文：

> 工作认真负责，能够承受一定压力，学习能力强。
>
> 在校期间担任学生社团负责人，组织过多次校园活动。
>
> 求职意向：地图出行相关岗位，期待长期发展（样本编号 16-0014）。
>

标注实体：

（无实体）

| 复核结论 | 备注 |
| --- | --- |
|  |  |


