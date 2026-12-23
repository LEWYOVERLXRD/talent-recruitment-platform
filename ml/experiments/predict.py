# -*- coding: utf-8 -*-
"""推理入口：加载 ckpt，对指定 split 产出 PROTOCOL §7 JSONL + timing JSON。

用法（仓库根目录）：
  python ml/experiments/predict.py --ckpt-dir ml/experiments/artifacts/resumeft_ckpt \
      --samples ml/data/samples/samples.jsonl --split ml/data/splits/test.json \
      --out ml/experiments/artifacts/pred_C_resumeft.jsonl --system-name C_resumeft

- token 级 BIO 用 offsets（BertTokenizerFast 的 offset_mapping；CharTokenizer 同口径）
  解码回字符区间，过滤 [CLS]/[SEP]/[PAD]。
- jobft（B）语境标签惰性导入 ml.experiments.rule_context（只读；
  运行时不存在则报错提示）。
"""
from __future__ import annotations

import argparse
import importlib
import json
import sys
import time
from pathlib import Path

import torch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from ml.experiments import common
from ml.experiments.model import load_checkpoint

RULE_LABELER_CANDIDATES = [
    "rule_label",
    "classify_context",
    "label_for_mention",
    "predict_context",
    "rule_context_label",
]


# ---------------------------------------------------------------- rule_context 惰性解析（基线组文件，只读）

def resolve_rule_labeler():
    """惰性导入 ml.experiments.rule_context，返回 (text, start, end) -> label 的可调用对象。
    文件不存在或接口不匹配时给出明确报错（不静默降级）。"""
    try:
        mod = importlib.import_module("ml.experiments.rule_context")
    except ImportError as e:
        raise RuntimeError(
            "jobft 预测的语境标签依赖 ml/experiments/rule_context.py。"
            "当前该模块不存在或无法导入，请检查仓库 ml/ 资产是否完整后再运行 jobft 预测。"
            f"（原始错误：{e}）"
        ) from e
    for name in RULE_LABELER_CANDIDATES:
        fn = getattr(mod, name, None)
        if callable(fn):
            return fn
    raise RuntimeError(
        "ml/experiments/rule_context.py 已存在，但未找到兼容的语境分类入口（尝试过 "
        f"{RULE_LABELER_CANDIDATES}）。请与基线组对齐接口：预期 (text, start, end) -> label_str。"
    )


# ---------------------------------------------------------------- tokenizer 统一封装

def encode_texts(tokenizer, texts: list[str], max_len: int) -> dict:
    """CharTokenizer 与 HF fast tokenizer 的统一编码（list[list] 形式）。"""
    if hasattr(tokenizer, "itos"):  # CharTokenizer
        enc = tokenizer.encode(texts, max_len=max_len)
        return {k: list(v) for k, v in enc.items()}
    enc = tokenizer(
        texts,
        return_offsets_mapping=True,
        return_special_tokens_mask=True,
        padding=True,
        truncation=True,
        max_length=max_len,
    )
    return {k: [list(x) for x in enc[k]] for k in enc.keys()}


def load_tokenizer_for_config(config: dict, ckpt_dir: Path):
    if config.get("tokenizer") == "char":
        return common.CharTokenizer.load(Path(ckpt_dir) / "char_tokenizer.json")
    from transformers import AutoTokenizer

    return AutoTokenizer.from_pretrained(config["backbone"], use_fast=True)


# ---------------------------------------------------------------- 单样本推理与解码

def decode_bio_argmax(
    token_logits: torch.Tensor,
    offsets: list,
    special_tokens_mask: list | None = None,
) -> list[str]:
    """argmax BIO；特殊 token / 空区间 offset 位置强制 O。"""
    pred = token_logits.argmax(dim=-1).tolist()
    tags = []
    for i, tid in enumerate(pred):
        off = offsets[i] if i < len(offsets) else (0, 0)
        special = bool(special_tokens_mask[i]) if special_tokens_mask and i < len(special_tokens_mask) else False
        if special or (off[0] >= off[1]):
            tags.append("O")
        else:
            tags.append(common.BIO_TAGS[tid])
    return tags


def run_inference(
    model,
    tokenizer,
    samples: list[dict],
    system_name: str,
    rule_labeler=None,
    max_len: int = 128,
) -> tuple[list[dict], list[float]]:
    """逐样本推理（batch=1，保证 per-sample timing 准确），返回 (§7 记录, 每样本毫秒)。"""
    model.eval()
    # 推理张量与模型同设备：从模型参数推断实际设备（ckpt 加载后由调用方 .to(device)）
    device = next(model.parameters()).device
    records: list[dict] = []
    ms_list: list[float] = []
    label_set = set(common.CONTEXT_LABELS)
    with torch.no_grad():
        for sample in samples:
            t0 = time.perf_counter()
            doc_id = str(sample["id"])
            text = sample["text"]
            enc = encode_texts(tokenizer, [text], max_len=max_len)
            input_ids = torch.tensor([enc["input_ids"][0]], dtype=torch.long, device=device)
            attention_mask = torch.tensor([enc["attention_mask"][0]], dtype=torch.long, device=device)
            out = model(input_ids=input_ids, attention_mask=attention_mask)
            offsets = [tuple(x) for x in enc["offset_mapping"][0]]
            special = enc.get("special_tokens_mask")
            special = special[0] if special else None
            tags = decode_bio_argmax(out["token_logits"][0], offsets, special)
            token_spans = common.bio_to_token_spans(tags)
            hidden = out["hidden"]
            for ts, te in token_spans:
                cs, ce = common.token_span_to_char_span(offsets, ts, te)
                if cs >= ce or cs < 0 or ce > len(text):
                    continue
                skill = text[cs:ce]
                try:
                    if rule_labeler is not None:
                        # B 路径：语境来自规则分类器（其 segment_of 对跨句 span 同样抛 ValueError）
                        label = rule_labeler(text, cs, ce)
                        if label not in label_set:
                            raise RuntimeError(
                                f"rule_context 返回了未知 label {label!r}（不在 5 类口径内）"
                            )
                    else:
                        logits = model.context_logits_for_spans(hidden, [[(ts, te)]])
                        label = common.CONTEXT_LABELS[int(logits[0].argmax(dim=-1))]
                    evidence = common.evidence_for_span(text, cs, ce)
                except ValueError:
                    # 预测 span 覆盖了切分符/横跨句子（如标点被误报为技能）：
                    # 无法定位包含该提及的完整原句，按 §1/§3 输出必须可校验，丢弃该预测。
                    continue
                records.append(
                    {
                        "doc_id": doc_id,
                        "skill": skill,
                        "start": cs,
                        "end": ce,
                        "label": label,
                        "evidence_sentence": evidence,
                        "system": system_name,
                    }
                )
            ms_list.append((time.perf_counter() - t0) * 1000.0)
    return records, ms_list


def validate_records(records: list[dict], samples: list[dict]) -> None:
    """§7 schema + §3 区间合法性硬校验（对预测侧可校验的部分）。"""
    text_by_id = {str(s["id"]): s["text"] for s in samples}
    for r in records:
        for key in ("doc_id", "skill", "start", "end", "label", "evidence_sentence", "system"):
            if key not in r:
                raise AssertionError(f"预测记录缺字段 {key}: {r}")
        text = text_by_id.get(r["doc_id"])
        if text is None:
            raise AssertionError(f"预测记录 doc_id 未知: {r['doc_id']}")
        if not (isinstance(r["start"], int) and isinstance(r["end"], int) and 0 <= r["start"] < r["end"] <= len(text)):
            raise AssertionError(f"区间非法: {r}")
        if text[r["start"] : r["end"]] != r["skill"]:
            raise AssertionError(f"skill 与区间不一致: {r}")
        if r["label"] not in common.CONTEXT_LABELS:
            raise AssertionError(f"label 非 5 类: {r}")
        if r["evidence_sentence"] not in text:
            raise AssertionError(f"evidence_sentence 不是原文逐字子串: {r}")
        if not (r["evidence_sentence"].find(text[r["start"] : r["end"]]) >= 0):
            raise AssertionError(f"evidence_sentence 未包含提及: {r}")


def p95(values: list[float]) -> float:
    """nearest-rank p95。"""
    if not values:
        return 0.0
    s = sorted(values)
    import math

    return s[max(0, math.ceil(0.95 * len(s)) - 1)]


def write_timing(
    path: Path,
    system_name: str,
    ms_list: list[float],
    device: str = "cpu",
    peak_memory: dict | None = None,
) -> None:
    payload = {
        "system": system_name,
        "n_samples": len(ms_list),
        "per_sample_ms": [round(x, 3) for x in ms_list],
        "mean_ms": round(sum(ms_list) / len(ms_list), 3) if ms_list else 0.0,
        "p95_ms": round(p95(ms_list), 3),
        "total_ms": round(sum(ms_list), 3),
        "device": str(device),
        "peak_memory": peak_memory,
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        **common.env_info(device),
    }
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)


# ---------------------------------------------------------------- CLI

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="技能提及 NER + 语境 推理")
    ap.add_argument("--ckpt-dir", required=True)
    ap.add_argument("--samples", required=True, help="samples.jsonl 路径")
    ap.add_argument("--split", required=True, help="ml/data/splits/<split>.json（id 列表）")
    ap.add_argument("--out", required=True, help="输出 JSONL 路径（§7 格式）")
    ap.add_argument("--system-name", default=None, help="默认取 ckpt config 中的 system_name")
    ap.add_argument(
        "--device",
        default="auto",
        help="显式设备：auto|cpu|cuda|cuda:N（默认 auto；显式 CUDA 不可用会直接报错）",
    )
    args = ap.parse_args(argv)

    ckpt_dir = Path(args.ckpt_dir)
    if not (ckpt_dir / "config.json").exists():
        print(f"[predict] ckpt 不存在：{ckpt_dir / 'config.json'}，请先运行 ml/experiments/train.py", file=sys.stderr)
        return 2
    samples_path = Path(args.samples)
    split_path = Path(args.split)
    if not samples_path.exists():
        print(f"[predict] 样本文件不存在：{samples_path}（数据未冻结/未生成）", file=sys.stderr)
        return 2
    if not split_path.exists():
        print(f"[predict] split 文件不存在：{split_path}（数据未冻结/未生成）", file=sys.stderr)
        return 2

    model, config = load_checkpoint(ckpt_dir)
    device = common.ensure_device(args.device)  # 显式设备选择（auto/cpu/cuda:N）
    model.to(device)
    if device.type == "cuda":
        torch.cuda.reset_peak_memory_stats(device)
    tokenizer = load_tokenizer_for_config(config, ckpt_dir)
    system_name = args.system_name or config.get("system_name", "unknown")
    if system_name not in ("A_dict", "B_jobft", "C_resumeft", "smoke_random"):
        print(f"[predict] system 名 {system_name!r} 不在 PROTOCOL §7 允许集合", file=sys.stderr)
        return 2

    rule_labeler = None
    if config.get("mode") == "jobft" or system_name == "B_jobft":
        rule_labeler = resolve_rule_labeler()

    samples = common.load_jsonl(samples_path)
    ids = common.load_split_ids(split_path)
    selected = common.filter_by_ids(samples, ids)
    if len(selected) != len(ids):
        missing = sorted(set(ids) - {str(s["id"]) for s in selected})
        print(f"[predict] split 中的 id 缺失于样本文件：{missing[:5]} ...", file=sys.stderr)
        return 2

    records, ms_list = run_inference(
        model, tokenizer, selected, system_name, rule_labeler=rule_labeler,
        max_len=int(config.get("max_len", 128)),
    )
    validate_records(records, selected)

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    timing_path = out_path.parent / f"timing_{system_name}.json"
    peak = common.peak_memory_stats(device)
    write_timing(timing_path, system_name, ms_list, device=str(device), peak_memory=peak)
    print(
        f"[predict] {system_name}: {len(selected)} 样本 -> {len(records)} 条提及，"
        f"mean {payload_mean(ms_list):.1f} ms/样本，p95 {p95(ms_list):.1f} ms，device={device}"
    )
    print(f"[predict] 输出：{out_path}")
    print(f"[predict] timing：{timing_path}")
    return 0


def payload_mean(values):
    return sum(values) / len(values) if values else 0.0


if __name__ == "__main__":
    raise SystemExit(main())
