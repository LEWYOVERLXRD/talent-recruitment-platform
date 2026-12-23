# -*- coding: utf-8 -*-
"""A 词典基线：技能词表最长匹配 + 规则语境分类（PROTOCOL §7，system="A_dict"）。

匹配口径：
- 逐字符 NFKC+casefold 归一并保留原文下标映射（不去空白，避免 "Spring Boot"
  类含空格 surface 断裂；normalize 去空白版仅用于去重口径）；
- 每个位置取最长匹配（JavaScript 优先于 Java，MySQL 优先于 SQL）；
- 已命中区间不再参与后续匹配（防重叠）；
- 语境标签调 ml.experiments.rule_context.classify_context（clause 级规则）。

用法（仓库根目录）：
  python ml/experiments/dict_baseline.py --vocab ml/data/skill_vocab.json \
      --samples ml/data/samples/samples.jsonl --split ml/data/splits/test.json \
      --out ml/experiments/artifacts/pred_A_dict.jsonl \
      --timing-out ml/experiments/artifacts/timing_A_dict.json

库用法：
  from ml.experiments.dict_baseline import predict
  mentions = predict(text, vocab_path="ml/data/skill_vocab.json")
  # -> [{"skill","start","end","label","evidence_sentence"}, ...]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
import unicodedata
from pathlib import Path

ML_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = ML_ROOT.parent
sys.path.insert(0, str(REPO_ROOT))

from ml.experiments import rule_context

SENT_SPLIT_RE = re.compile(r"[。！？；\n!?]+")

# ---------------------------------------------------------------- 归一化与匹配

def _norm_char(ch: str) -> str:
    return unicodedata.normalize("NFKC", ch).casefold()


def build_norm_map(text: str) -> tuple[str, list[int]]:
    """逐字符 NFKC+casefold（不去空白），返回 (归一串, 每个归一字符的原文下标)。"""
    chars: list[str] = []
    origin: list[int] = []
    for i, ch in enumerate(text):
        for c in _norm_char(ch):
            chars.append(c)
            origin.append(i)
    return "".join(chars), origin


class DictMatcher:
    """最长匹配词典（构造时按 surface 归一长度降序）。"""

    def __init__(self, skills: list[dict]):
        self.entries: list[tuple[str, str]] = []  # (surface_norm, canonical)
        for item in skills:
            name = item["name"]
            for surface in [name] + list(item.get("aliases") or []):
                snorm = "".join(_norm_char(c) for c in surface)
                if snorm and not any(e[0] == snorm and e[1] == name for e in self.entries):
                    self.entries.append((snorm, name))
        # 长度降序：同位置最长优先
        self.entries.sort(key=lambda e: len(e[0]), reverse=True)

    def match(self, text: str) -> list[tuple[int, int, str]]:
        """返回 [(start, end, canonical)]，区间互不重叠、从左到右。"""
        norm, origin = build_norm_map(text)
        out: list[tuple[int, int, str]] = []
        consumed_to = -1  # 已命中区间覆盖到的原文下标（exclusive）
        p = 0
        n = len(norm)
        while p < n:
            hit = None
            for snorm, canon in self.entries:
                if norm.startswith(snorm, p):
                    hit = (snorm, canon)
                    break
            if hit is not None:
                snorm, canon = hit
                start = origin[p]
                end = origin[p + len(snorm) - 1] + 1
                if start >= consumed_to:  # 不与已命中区间重叠
                    out.append((start, end, canon))
                    consumed_to = end
                p += len(snorm)
            else:
                p += 1
        return out


# ---------------------------------------------------------------- 单文本预测

def predict(text: str, vocab_path: str | None = None, matcher: DictMatcher | None = None) -> list[dict]:
    """对一段简历文本做词典匹配 + 规则语境分类。

    :param text: 简历文本
    :param vocab_path: ml/data/skill_vocab.json 路径（matcher 未提供时必须给出）
    :param matcher: 预构建的 DictMatcher（性能敏感调用方复用）
    :return: [{"skill","start","end","label","evidence_sentence"}]（PROTOCOL §7 字段，doc_id/system 由调用方补）
    """
    if matcher is None:
        if not vocab_path:
            raise ValueError("predict 需要 vocab_path 或 matcher")
        with open(vocab_path, encoding="utf-8") as f:
            vocab = json.load(f)
        matcher = DictMatcher(vocab["skills"])
    mentions = []
    for start, end, canon in matcher.match(text):
        label = rule_context.classify_context(text, start, end)
        mentions.append(
            {
                "skill": canon,
                "start": start,
                "end": end,
                "label": label,
                "evidence_sentence": rule_context.segment_of(text, start, end),
            }
        )
    return mentions


# ---------------------------------------------------------------- 批量 CLI

def _p95(values: list[float]) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    import math

    return s[max(0, math.ceil(0.95 * len(s)) - 1)]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="A 词典基线（最长匹配 + 规则语境）")
    ap.add_argument("--vocab", default=str(ML_ROOT / "data" / "skill_vocab.json"))
    ap.add_argument("--samples", default=str(ML_ROOT / "data" / "samples" / "samples.jsonl"))
    ap.add_argument("--split", default=str(ML_ROOT / "data" / "splits" / "test.json"))
    ap.add_argument("--out", default=str(ML_ROOT / "experiments" / "artifacts" / "pred_A_dict.jsonl"))
    ap.add_argument("--timing-out", default=str(ML_ROOT / "experiments" / "artifacts" / "timing_A_dict.json"))
    args = ap.parse_args(argv)

    with open(args.vocab, encoding="utf-8") as f:
        vocab = json.load(f)
    matcher = DictMatcher(vocab["skills"])

    samples: list[dict] = []
    with open(args.samples, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                samples.append(json.loads(line))
    split = json.loads(Path(args.split).read_text(encoding="utf-8"))
    ids = set(split["ids"] if isinstance(split, dict) else split)
    selected = [s for s in samples if s["id"] in ids]
    if len(selected) != len(ids):
        print(f"[dict_baseline] split 样本缺失：{len(ids) - len(selected)}", file=sys.stderr)
        return 2
    if not (ML_ROOT / "data" / "splits" / "test_manifest.json").exists():
        print("[dict_baseline] 测试集未冻结（缺 ml/data/splits/test_manifest.json），拒绝出预测", file=sys.stderr)
        return 2

    records: list[dict] = []
    ms_list: list[float] = []
    for s in selected:
        t0 = time.perf_counter()
        mentions = predict(s["text"], matcher=matcher)
        ms_list.append((time.perf_counter() - t0) * 1000.0)
        for m in mentions:
            records.append(
                {
                    "doc_id": s["id"],
                    "skill": m["skill"],
                    "start": m["start"],
                    "end": m["end"],
                    "label": m["label"],
                    "evidence_sentence": m["evidence_sentence"],
                    "system": "A_dict",
                }
            )

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    timing = {
        "system": "A_dict",
        "n_samples": len(ms_list),
        "mean_ms": round(sum(ms_list) / len(ms_list), 3) if ms_list else 0.0,
        "p95_ms": round(_p95(ms_list), 3),
        "total_ms": round(sum(ms_list), 3),
        "device": "cpu",
        "n_records": len(records),
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }
    Path(args.timing_out).write_text(json.dumps(timing, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        f"[dict_baseline] {len(selected)} 样本 -> {len(records)} 条提及，"
        f"mean {timing['mean_ms']} ms/样本，p95 {timing['p95_ms']} ms"
    )
    print(f"[dict_baseline] 输出：{out_path}")
    print(f"[dict_baseline] timing：{args.timing_out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
