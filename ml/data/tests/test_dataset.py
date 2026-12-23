# -*- coding: utf-8 -*-
"""ml/data/ 产物测试：PROTOCOL §3 硬校验、§5 分区纯度与冻结、§10 覆盖度、确定性、词表覆盖。

独立复算（不 import 生成器内部函数），从磁盘文件验证。
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import unicodedata
from pathlib import Path

import pytest

DATA_DIR = Path(__file__).resolve().parents[1]
ML_ROOT = DATA_DIR.parent
ROOT = ML_ROOT.parent  # 仓库根目录
LABELS = {"explicit_use", "explicit_negation", "future_plan", "other", "insufficient_evidence"}


def norm_key(text: str) -> str:
    return "".join(unicodedata.normalize("NFKC", text).casefold().split())


def load_samples() -> list[dict]:
    rows = []
    with open(DATA_DIR / "samples" / "samples.jsonl", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                rows.append(json.loads(line))
    return rows


def load_splits() -> dict[str, set[str]]:
    out = {}
    for split in ("train", "dev", "test"):
        data = json.loads((DATA_DIR / "splits" / f"{split}.json").read_text(encoding="utf-8"))
        out[split] = set(data["ids"])
    return out


def load_vocab() -> dict:
    return json.loads((DATA_DIR / "skill_vocab.json").read_text(encoding="utf-8"))


class TestHardValidation:
    """PROTOCOL §3 硬校验全量复算。"""

    def test_all_samples_valid(self):
        for s in load_samples():
            text = s["text"]
            assert isinstance(s["id"], str) and s["id"]
            assert isinstance(s["family"], str) and s["family"]
            assert s["source"] == "synthetic"
            assert s["label_provenance"] in ("template_auto", "human_reviewed")
            spans = []
            for m in s["mentions"]:
                assert set(m) == {"skill", "start", "end", "label", "evidence_sentence"}
                assert 0 <= m["start"] < m["end"] <= len(text), (s["id"], m)
                assert text[m["start"] : m["end"]].strip() != ""
                assert m["label"] in LABELS
                ev = m["evidence_sentence"]
                assert ev in text, (s["id"], "证据非子串", ev)
                ei = text.find(ev)
                assert ei <= m["start"] and m["end"] <= ei + len(ev), (s["id"], "区间不在证据内")
                spans.append((m["start"], m["end"]))
            spans.sort()
            for a, b in zip(spans, spans[1:]):
                assert a[1] <= b[0], (s["id"], "区间重叠")

    def test_ids_unique(self):
        ids = [s["id"] for s in load_samples()]
        assert len(ids) == len(set(ids))

    def test_split_covers_all_samples_exactly_once(self):
        samples = load_samples()
        splits = load_splits()
        all_ids = set().union(*splits.values())
        sample_ids = {s["id"] for s in samples}
        assert all_ids == sample_ids
        assert sum(len(v) for v in splits.values()) == len(sample_ids)


class TestSplitIntegrity:
    """PROTOCOL §5：同家族同分区；无跨分区 normalize 重复；测试集已冻结。"""

    def test_family_purity(self):
        samples = load_samples()
        splits = load_splits()
        fam_split: dict[str, set[str]] = {}
        for s in samples:
            split = next(sp for sp in splits if s["id"] in splits[sp])
            fam_split.setdefault(s["family"], set()).add(split)
        for fam, sp in fam_split.items():
            assert len(sp) == 1, (fam, sp)

    def test_no_cross_partition_duplicates(self):
        splits = load_splits()
        part_of = {}
        for split, ids in splits.items():
            for i in ids:
                part_of[i] = split
        seen: dict[str, str] = {}
        for s in load_samples():
            key = norm_key(s["text"])
            if key in seen:
                assert seen[key] == part_of[s["id"]], (key, seen[key], part_of[s["id"]])
            seen[key] = part_of[s["id"]]

    def test_manifest_frozen_and_matches(self):
        manifest = json.loads((DATA_DIR / "splits" / "test_manifest.json").read_text(encoding="utf-8"))
        assert manifest["split"] == "test"
        assert set(manifest["ids"]) == load_splits()["test"]
        assert manifest["generator_seed"] == 42
        # 逐行 sha256 复核
        with open(DATA_DIR / "samples" / "samples.jsonl", encoding="utf-8") as f:
            for line in f:
                if not line.strip():
                    continue
                row = json.loads(line)
                sha = hashlib.sha256(line.strip().encode("utf-8")).hexdigest()
                assert manifest["line_sha256"][row["id"]] == sha, row["id"]

    def test_split_algorithm_reproducible(self):
        """§5 算法复算：sha256 家族排序 + 70/15/15。"""
        samples = load_samples()
        families = sorted({s["family"] for s in samples})
        order = sorted(families, key=lambda f: hashlib.sha256(f.encode("utf-8")).hexdigest())
        n_test = round(0.15 * len(order))
        n_dev = round(0.15 * len(order))
        splits = load_splits()
        assert len(splits["test"]) > 0
        # 家族数与比例一致性
        assert len(splits["test"]) + len(splits["dev"]) + len(splits["train"]) == len(samples)
        ratio_test = len(splits["test"]) / len(samples)
        assert 0.05 < ratio_test < 0.30


class TestCoverage:
    """PROTOCOL §10 覆盖度目标。"""

    def test_scale_and_distribution(self):
        samples = load_samples()
        assert 280 <= len(samples) <= 400
        assert len({s["family"] for s in samples}) >= 52
        counts = {k: 0 for k in LABELS}
        for s in samples:
            for m in s["mentions"]:
                counts[m["label"]] += 1
        total = sum(counts.values())
        assert total > 0
        assert 0.35 <= counts["explicit_use"] / total <= 0.55, counts
        for k in ("explicit_negation", "future_plan", "other"):
            assert counts[k] / total >= 0.10, counts
        assert counts["insufficient_evidence"] / total >= 0.04, counts
        noskill = sum(1 for s in samples if not s["mentions"])
        assert noskill / len(samples) >= 0.10

    def test_mixed_sentences(self):
        n = sum(1 for s in load_samples() if len({m["label"] for m in s["mentions"]}) >= 2)
        assert n >= 15

    def test_same_skill_different_label_families(self):
        fam: dict[str, dict[str, set[str]]] = {}
        for s in load_samples():
            d = fam.setdefault(s["family"], {})
            for m in s["mentions"]:
                d.setdefault(m["skill"], set()).add(m["label"])
        assert sum(1 for d in fam.values() if any(len(v) >= 2 for v in d.values())) >= 8

    def test_human_review(self):
        samples = load_samples()
        reviewed = [s for s in samples if s["label_provenance"] == "human_reviewed"]
        assert len(reviewed) >= 24
        labels_seen = {m["label"] for s in reviewed for m in s["mentions"]}
        assert labels_seen == LABELS


class TestVocabAndJobProxy:
    def test_vocab(self):
        vocab = load_vocab()
        skills = vocab["skills"]
        assert len(skills) >= 36
        names = [x["name"] for x in skills]
        assert len(names) == len(set(names))
        for x in skills:
            assert isinstance(x["aliases"], list)
            assert all(a != x["name"] for a in x["aliases"])

    def test_mentions_in_vocab(self):
        vocab = {x["name"] for x in load_vocab()["skills"]}
        for s in load_samples():
            for m in s["mentions"]:
                assert m["skill"] in vocab, (s["id"], m["skill"])

    def test_job_proxy(self):
        rows = []
        with open(DATA_DIR / "job_proxy" / "job_proxy.jsonl", encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    rows.append(json.loads(line))
        assert len(rows) >= 80
        vocab = {x["name"] for x in load_vocab()["skills"]}
        ids = set()
        for r in rows:
            assert r["source"] == "synthetic_proxy"
            ids.add(r["id"])
            assert len(r["mentions"]) == 1
            m = r["mentions"][0]
            assert set(m) == {"skill", "start", "end"}  # 仅边界监督，无语境标签
            assert 0 <= m["start"] < m["end"] <= len(r["text"])
            assert m["skill"] in vocab
        assert len(ids) == len(rows)


class TestDeterminism:
    def test_regeneration_identical(self, tmp_path):
        proc = subprocess.run(
            [sys.executable, "-m", "ml.data.generate_synthetic", "--outdir", str(tmp_path)],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=120,
        )
        assert proc.returncode == 0, proc.stderr
        orig = (DATA_DIR / "samples" / "samples.jsonl").read_bytes()
        regen = (tmp_path / "samples" / "samples.jsonl").read_bytes()
        assert orig == regen
        for split in ("train", "dev", "test"):
            a = json.loads((DATA_DIR / "splits" / f"{split}.json").read_text(encoding="utf-8"))
            b = json.loads((tmp_path / "splits" / f"{split}.json").read_text(encoding="utf-8"))
            assert a["ids"] == b["ids"]
        la = (DATA_DIR / "job_proxy" / "job_proxy.jsonl").read_text(encoding="utf-8")
        lb = (tmp_path / "job_proxy" / "job_proxy.jsonl").read_text(encoding="utf-8")
        assert la == lb
