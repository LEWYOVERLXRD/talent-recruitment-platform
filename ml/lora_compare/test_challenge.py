# -*- coding: utf-8 -*-
"""挑战集验证测试（lora_compare；PROTOCOL_LORA.md §2 预注册约束的机器检查）。"""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import unicodedata
from pathlib import Path

import pytest

ML_ROOT = Path(__file__).resolve().parents[1]
ROOT = ML_ROOT.parent  # 仓库根目录
sys.path.insert(0, str(ROOT))

CH = Path(__file__).resolve().parent / "challenge"
LABELS = {"explicit_use", "explicit_negation", "future_plan", "other", "insufficient_evidence"}
CATEGORIES = {"C1_team_other", "C2_conditional_negation", "C3_plan", "C4_same_skill_multi",
              "C5_confusable", "C6_genuine_use", "C7_insufficient", "NS_noskill"}


def _norm(text: str) -> str:
    return "".join(unicodedata.normalize("NFKC", text).casefold().split())


def load_rows() -> list[dict]:
    return [json.loads(l) for l in (CH / "challenge_all.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]


def load_split(split: str) -> set[str]:
    return set(json.loads((CH / "splits" / f"{split}.json").read_text(encoding="utf-8"))["ids"])


def surface_occurrences(text: str, surface: str) -> list[tuple[int, int]]:
    chars, origin = [], []
    for i, ch in enumerate(text):
        for c in unicodedata.normalize("NFKC", ch).casefold():
            chars.append(c)
            origin.append(i)
    norm = "".join(chars)
    snorm = "".join(unicodedata.normalize("NFKC", c).casefold() for c in surface)
    out, st = [], norm.find(snorm)
    while st != -1:
        out.append((origin[st], origin[st + len(snorm) - 1] + 1))
        st = norm.find(snorm, st + 1)
    return out


class TestChallengeSet:
    def test_schema_hard_validation(self):
        from ml.evaluation import metrics

        rows = load_rows()
        errors = metrics.validate_dataset(rows)
        assert errors == [], errors[:5]

    def test_family_isolation(self):
        rows = load_rows()
        fam_split: dict[str, set[str]] = {}
        for r in rows:
            fam_split.setdefault(r["family"], set()).add(r["split"])
        assert all(len(v) == 1 for v in fam_split.values())

    def test_splits_partition(self):
        rows = load_rows()
        ids = {r["id"] for r in rows}
        train, dev, test = load_split("train"), load_split("dev"), load_split("test")
        assert train | dev | test == ids
        assert not (train & dev) and not (train & test) and not (dev & test)

    def test_text_uniqueness(self):
        seen = set()
        for r in load_rows():
            key = _norm(r["text"])
            assert key not in seen
            seen.add(key)

    def test_manifest_hashes(self):
        manifest = json.loads((CH / "CHALLENGE_MANIFEST.json").read_text(encoding="utf-8"))
        for line in (CH / "challenge_all.jsonl").read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            sha = hashlib.sha256(line.strip().encode("utf-8")).hexdigest()
            assert manifest["line_sha256"][row["id"]] == sha

    def test_test_split_category_and_label_coverage(self):
        rows = [r for r in load_rows() if r["split"] == "test"]
        cats = {r["category"] for r in rows}
        assert cats == CATEGORIES
        labels = [m["label"] for r in rows for m in r["mentions"]]
        for lab in LABELS:
            assert labels.count(lab) >= 3, (lab, labels.count(lab))

    def test_vocab_surface_audit(self):
        vocab = json.loads((ML_ROOT / "data" / "skill_vocab.json").read_text(encoding="utf-8"))
        surfaces = [s["name"] for s in vocab["skills"]]
        surfaces += [a for s in vocab["skills"] for a in s["aliases"]]
        names = {s["name"] for s in vocab["skills"]}
        for r in load_rows():
            spans = [(m["start"], m["end"]) for m in r["mentions"]]
            for m in r["mentions"]:
                assert m["skill"] in names
            for surf in surfaces:
                for os_, oe_ in surface_occurrences(r["text"], surf):
                    assert any(ms <= os_ and oe_ <= me for ms, me in spans), (r["id"], surf)

    def test_same_skill_multi_families(self):
        """C4/C5-03 家族：同一文档内同一技能多次提及且标签不同。"""
        rows = load_rows()
        multi = [r for r in rows if r["category"] in ("C4_same_skill_multi", "C5_confusable")]
        n_multi = 0
        for r in multi:
            by_skill: dict[str, set[str]] = {}
            for m in r["mentions"]:
                by_skill.setdefault(m["skill"], set()).add(m["label"])
            if any(len(v) >= 2 for v in by_skill.values()):
                n_multi += 1
        assert n_multi >= 10, n_multi  # C4(≥3 家族×~5) + C5-03 家族

    def test_determinism(self, tmp_path):
        proc = subprocess.run(
            [sys.executable, "-m", "ml.lora_compare.make_challenge_set", "--outdir", str(tmp_path)],
            cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", timeout=120,
        )
        assert proc.returncode == 0, proc.stderr
        a = (CH / "challenge_all.jsonl").read_bytes()
        b = (tmp_path / "challenge" / "challenge_all.jsonl").read_bytes()
        assert a == b
        for split in ("train", "dev", "test"):
            ja = json.loads((CH / "splits" / f"{split}.json").read_text(encoding="utf-8"))
            jb = json.loads((tmp_path / "challenge" / "splits" / f"{split}.json").read_text(encoding="utf-8"))
            assert ja["ids"] == jb["ids"]

    def test_multisentence_structure(self):
        """挑战集与父数据集的结构差异：多句文档占比 ≥ 25%。"""
        rows = load_rows()
        import re

        multi_sent = sum(1 for r in rows if re.search(r"[。！？；]", r["text"][:-1]))
        assert multi_sent / len(rows) >= 0.25, multi_sent
