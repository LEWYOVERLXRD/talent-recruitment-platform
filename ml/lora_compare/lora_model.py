# -*- coding: utf-8 -*-
"""LoRA 封装（lora_compare；PROTOCOL_LORA.md §3 预注册：r=8, α=16, 目标=attention query/value）。

- 基座冻结（requires_grad=False），仅 LoRA A/B 与任务头可训练；
- 适配器存取：仅保存可训练参数（增量文件）；
- 重载：固定基座 hfl/rbt3（本地缓存，与父实验同一快照）+ 适配器权重。
"""
from __future__ import annotations

import math
from pathlib import Path

import torch
import torch.nn as nn

LORA_R = 8
LORA_ALPHA = 16.0


class LoRALinear(nn.Module):
    """冻结的基座 Linear + 低秩旁路：y = W0·x + (α/r)·B(A·x)；B 初始化为 0（起点=原模型）。"""

    def __init__(self, base: nn.Linear, r: int = LORA_R, alpha: float = LORA_ALPHA):
        super().__init__()
        self.base = base
        for p in self.base.parameters():
            p.requires_grad_(False)
        self.lora_A = nn.Parameter(torch.empty(r, base.in_features))
        self.lora_B = nn.Parameter(torch.zeros(base.out_features, r))
        nn.init.kaiming_uniform_(self.lora_A, a=math.sqrt(5))
        self.scaling = alpha / r

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.base(x) + self.scaling * (x @ self.lora_A.transpose(0, 1) @ self.lora_B.transpose(0, 1))


def apply_lora(backbone: nn.Module, r: int = LORA_R, alpha: float = LORA_ALPHA) -> int:
    """把每个 encoder 层的 attention query/value 替换为 LoRALinear；返回替换数。"""
    n = 0
    for layer in backbone.encoder.layer:
        att = layer.attention.self
        att.query = LoRALinear(att.query, r, alpha)
        att.value = LoRALinear(att.value, r, alpha)
        n += 2
    return n


def freeze_base(model: nn.Module) -> None:
    """冻结基座全部参数（LoRA A/B 除外）。"""
    for name, p in model.backbone.named_parameters():
        if "lora_" not in name:
            p.requires_grad_(False)


def trainable_names(model: nn.Module) -> list[str]:
    return [n for n, p in model.named_parameters() if p.requires_grad]


def param_stats(model: nn.Module) -> dict:
    trainable = sum(p.numel() for p in model.parameters() if p.requires_grad)
    total = sum(p.numel() for p in model.parameters())
    return {"trainable_params": trainable, "frozen_params": total - trainable, "total_params": total}


def save_adapter(model: nn.Module, path: Path, config: dict) -> dict:
    """仅保存可训练参数（LoRA + 双头）——增量检查点。"""
    names = set(trainable_names(model))
    state = {k: v.detach().cpu().clone() for k, v in model.state_dict().items() if k in names}
    payload = {"config": config, "state": state, "n_tensors": len(state)}
    path.parent.mkdir(parents=True, exist_ok=True)
    torch.save(payload, path)
    return {"adapter_path": str(path), "n_tensors": len(state)}


def save_full(model: nn.Module, path: Path, config: dict) -> dict:
    """全量微调检查点（完整 state_dict）。"""
    payload = {"config": config, "state": model.state_dict()}
    path.parent.mkdir(parents=True, exist_ok=True)
    torch.save(payload, path)
    return {"ckpt_path": str(path)}


def build_lora_model(build_backbone) -> tuple[nn.Module, dict]:
    """从固定基座构建 LoRA 模型（供训练起点与回读共用，保证同构）。"""
    from ml.experiments.model import SkillModel

    backbone = build_backbone()
    n_wrapped = apply_lora(backbone)
    model = SkillModel(backbone)
    freeze_base(model)
    return model, {"n_wrapped_linears": n_wrapped, "lora_r": LORA_R, "lora_alpha": LORA_ALPHA}


def load_adapter(model: nn.Module, path: Path) -> None:
    """把适配器权重载入已构建的 LoRA 模型（严格校验键集合）。

    strict=False 的 missing 键合法地包含全部冻结基座键；正确的校验是：
    适配器键集 == 可训练参数键集，且 unexpected 为空。
    """
    payload = torch.load(path, map_location="cpu", weights_only=True)
    state = payload["state"]
    names = set(trainable_names(model))
    assert set(state) == names, f"适配器键集与可训练参数不一致：差 {set(state) ^ names}"
    missing, unexpected = model.load_state_dict(state, strict=False)
    assert not unexpected, f"适配器含未知键：{unexpected[:5]}"
    assert not (set(missing) & names), f"可训练键缺失：{sorted(set(missing) & names)[:5]}"


def load_full(build_backbone, path: Path) -> tuple[nn.Module, dict]:
    """回读全量检查点：重建 + 严格加载。"""
    from ml.experiments.model import SkillModel

    payload = torch.load(path, map_location="cpu", weights_only=True)
    model = SkillModel(build_backbone())
    model.load_state_dict(payload["state"], strict=True)
    model.eval()
    return model, payload["config"]
