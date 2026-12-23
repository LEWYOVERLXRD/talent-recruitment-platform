# 模型许可核验记录（训练实现组）

- 核验人：训练实现组
- 核验日期：2026-11-24
- 核验方法：`huggingface_hub.HfApi().model_info(repo)` 读取模型卡片元数据 `card_data.license` 与仓库当前 commit `sha`（第一手 API 数据，未转引二手描述）。
- 核验环境：Python 3.14.5，huggingface_hub 1.31.0，transformers 5.24.0，torch 2.15.0+cpu。

## 结论

两个候选模型许可均为 **apache-2.0**，允许下载权重、本地微调与推理使用。**主选 `hfl/rbt3`**（3 层 BERT，38,476,800 参数，hidden 768，CPU 友好）作为 B/C 实验编码器；`google-bert/bert-base-chinese`（12 层）为备选。sha 前 12 位与本记录一致，已复验。

## 明细

| 模型 | license | sha（commit） | 第一手 URL | 访问日期 |
|---|---|---|---|---|
| hfl/rbt3 | apache-2.0 | `0aa0527ff4170f29e1dfd3eb6ef60dc67e1bf75c` | https://huggingface.co/api/models/hfl/rbt3 （页面 https://huggingface.co/hfl/rbt3） | 2026-11-24 |
| google-bert/bert-base-chinese | apache-2.0 | `8f23c25b06e129b6c986331a13d8d025a92cf0ea` | https://huggingface.co/api/models/google-bert/bert-base-chinese （页面 https://huggingface.co/google-bert/bert-base-chinese） | 2026-11-24 |

## 本地下载与 forward 验证（hfl/rbt3）

- 首次下载（AutoTokenizer + AutoModel，进入本机 HF 缓存）：约 54 s（含网络传输）。
- 缓存二次加载（AutoModel）：约 13.6 s。
- 单条样本（12 token）CPU forward：约 12.4–13.2 ms（预热后稳定值；首跑约 23 ms）。
- 加载报告：MLM/NSP 头（`cls.*`）显示 UNEXPECTED，属预期（`AutoModel` 仅加载 encoder），encoder 权重全部匹配。
- 用途限制：仅用于本实验的 B（jobft）/C（resumeft）编码器及备选替换；不上传、不再分发权重。

## 复验命令

```bash
python -c "from huggingface_hub import HfApi; i=HfApi().model_info('hfl/rbt3'); print(i.card_data.license, i.sha)"
python -c "from huggingface_hub import HfApi; i=HfApi().model_info('google-bert/bert-base-chinese'); print(i.card_data.license, i.sha)"
```
