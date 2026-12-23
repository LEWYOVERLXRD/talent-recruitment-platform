# -*- coding: utf-8 -*-
"""SkillModel：backbone + token 分类头（BIO 3 类）+ 语境头（提及 mean-pool -> 5 类）。

backbone 两态：
(a) 随机小配置 BertConfig（smoke / 单测，离线）
(b) 预训练 hfl/rbt3（AutoModel，B/C 实验）

语境头训练用金标 span（teacher forcing），推理用 BIO 解码出的 span。
"""
from __future__ import annotations

from typing import Optional

import torch
import torch.nn as nn
from transformers import AutoModel, BertConfig, BertModel

from ml.experiments import common


def build_tiny_backbone(vocab_size: int) -> BertModel:
    cfg = BertConfig(
        vocab_size=vocab_size,
        hidden_size=128,
        num_hidden_layers=2,
        num_attention_heads=4,
        intermediate_size=256,
    )
    return BertModel(cfg)


def build_pretrained_backbone(model_name: str) -> BertModel:
    """hfl/rbt3 / bert-base-chinese（许可见 ml/experiments/MODEL_LICENSES.md，均 apache-2.0）。"""
    return AutoModel.from_pretrained(model_name)


class SkillModel(nn.Module):
    def __init__(self, backbone: nn.Module):
        super().__init__()
        self.backbone = backbone
        hidden = backbone.config.hidden_size
        self.token_head = nn.Linear(hidden, len(common.BIO_TAGS))
        self.context_head = nn.Linear(hidden, len(common.CONTEXT_LABELS))

    # -------- 基础部件 --------

    def encode(self, input_ids: torch.Tensor, attention_mask: torch.Tensor) -> torch.Tensor:
        out = self.backbone(input_ids=input_ids, attention_mask=attention_mask)
        return out.last_hidden_state

    def context_logits_for_spans(
        self, hidden: torch.Tensor, spans: list[list[tuple[int, int]]]
    ) -> torch.Tensor:
        """spans: 每 batch 元素的 token 级 [(ts,te),...]；对每个 span 的 token 表示
        做 mean-pool 后过语境头。返回 (span 总数, 5)。"""
        pooled = []
        for b, spans_b in enumerate(spans):
            for ts, te in spans_b:
                seg = hidden[b, ts:te]
                pooled.append(seg.mean(dim=0))
        if not pooled:
            return hidden.new_zeros((0, len(common.CONTEXT_LABELS)))
        return self.context_head(torch.stack(pooled, dim=0))

    def forward(
        self,
        input_ids: torch.Tensor,
        attention_mask: torch.Tensor,
        spans: Optional[list[list[tuple[int, int]]]] = None,
    ) -> dict:
        """spans 给定时（teacher forcing），语境头用这些 token 级 span 计算 logits。"""
        hidden = self.encode(input_ids, attention_mask)
        token_logits = self.token_head(hidden)
        context_logits = None
        if spans is not None:
            context_logits = self.context_logits_for_spans(hidden, spans)
        return {"token_logits": token_logits, "hidden": hidden, "context_logits": context_logits}


# ---------------------------------------------------------------- ckpt 保存 / 加载

def save_checkpoint(
    model: SkillModel,
    ckpt_dir,
    config: dict,
    extra_state: Optional[dict] = None,
) -> None:
    """config 记录：mode、system_name、tokenizer 类型、标签映射、backbone 来源等。
    state_dict 单独存 model.pt；backbone 为预训练时不复制权重副本里的 hub 缓存，
    只记录来源名（加载时重新 from_pretrained 再载头部与微调差量）。"""
    from pathlib import Path
    import json

    ckpt_dir = Path(ckpt_dir)
    ckpt_dir.mkdir(parents=True, exist_ok=True)
    state = {"model": model.state_dict()}
    if extra_state:
        state.update(extra_state)
    torch.save(state, ckpt_dir / "model.pt")
    with open(ckpt_dir / "config.json", "w", encoding="utf-8") as f:
        json.dump(config, f, ensure_ascii=False, indent=2)


def load_checkpoint(ckpt_dir) -> tuple[SkillModel, dict]:
    """重建模型并载入 state_dict。smoke 模式用随机小配置 + CharTokenizer；
    jobft/resumeft 用预训练 backbone（--model 记录在 config）。"""
    from pathlib import Path
    import json

    ckpt_dir = Path(ckpt_dir)
    with open(ckpt_dir / "config.json", "r", encoding="utf-8") as f:
        config = json.load(f)
    backbone_src = config["backbone"]
    if backbone_src == "tiny":
        backbone = build_tiny_backbone(config["vocab_size"])
    else:
        backbone = build_pretrained_backbone(backbone_src)
    model = SkillModel(backbone)
    state = torch.load(ckpt_dir / "model.pt", map_location="cpu", weights_only=True)
    model.load_state_dict(state["model"])
    model.eval()
    return model, config
