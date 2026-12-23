# -*- coding: utf-8 -*-
"""训练实现组快速单测：不跑完整训练、不依赖 ml/data 真实文件、不依赖其他模块文件。

覆盖：字符 tokenizer 往返；spans->BIO->spans（含相邻同技能提及）精确还原；
tiny 配置模型 forward 形状（两头）；预测记录 schema（PROTOCOL §7/§3 可校验部分）；
切句正则与协议（PROTOCOL §4）一致。
"""
from __future__ import annotations

import importlib
import json
import sys
from pathlib import Path

import pytest

torch = pytest.importorskip("torch", reason="需要 torch 才能导入实验模型模块")

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from ml.experiments import common
from ml.experiments import model as model_mod
from ml.experiments import predict as predict_mod
from ml.experiments import train as train_mod


# ---------------------------------------------------------------- PROTOCOL §4 切句

class TestSegmentation:
    def test_basic_split(self):
        assert common.split_segments("a。b！c？d；e\nf!g?h") == list("abcdefgh")

    def test_comma_and_en_period_do_not_split(self):
        text = "用 pytest 做回归，计划学习 Kubernetes 3.11。"
        segs = common.split_segments(text)
        # 逗号不切、英文句点不切（版本号）、中文句号切
        assert segs == ["用 pytest 做回归，计划学习 Kubernetes 3.11"]

    def test_empty_and_strip(self):
        assert common.split_segments("  你好。 世界 ！！") == ["你好", "世界"]
        assert common.split_segments("") == []
        assert common.split_segments("。。。") == []

    def test_segment_spans_are_verbatim_substrings(self):
        text = " 用 pytest 做回归。 计划学习 Kubernetes！ \n 熟悉 Docker；"
        for s, e, seg in common.segment_spans(text):
            assert text[s:e] == seg
            assert seg == seg.strip()

    def test_evidence_for_span(self):
        text = "用 pytest 做回归。计划学习 Kubernetes！"
        assert common.evidence_for_span(text, 2, 8) == "用 pytest 做回归"
        assert common.evidence_for_span(text, 15, 25) == "计划学习 Kubernetes"

    def test_normalize_matches_protocol(self):
        # §9：NFKC + 去全部空白 + casefold
        assert common.normalize("Ｋ 8ｓ") == "k8s"
        assert common.normalize("  Py test\n") == "pytest"


# ---------------------------------------------------------------- 字符 tokenizer

class TestCharTokenizer:
    def test_roundtrip_and_offsets(self, tmp_path):
        tok = common.CharTokenizer.build(["用 pytest 做回归测试。", "计划学习 Kubernetes。"])
        text = "用 pytest 做回归测试。"
        enc = tok.encode([text], max_len=64)
        ids, mask, offs, special = (
            enc["input_ids"][0],
            enc["attention_mask"][0],
            enc["offset_mapping"][0],
            enc["special_tokens_mask"][0],
        )
        assert ids[0] == common.CharTokenizer.CLS and ids[-1] == common.CharTokenizer.SEP
        # 实 token 数 = 字符数 + 2（CLS/SEP），offsets 逐字符覆盖
        assert len(ids) == len(text) + 2
        assert mask == [1] * len(ids)
        assert special[0] == 1 and special[-1] == 1 and sum(special) == 2
        assert [off for off, sp in zip(offs, special) if not sp] == [(i, i + 1) for i in range(len(text))]
        # 特殊 token 为空区间
        assert offs[0] == (0, 0) and offs[-1] == (0, 0)
        # id 还原字符（ids[0]=CLS，ids[1+k] 对应 text[k]）
        assert tok.itos[ids[1]] == "用"
        assert tok.itos[ids[2]] == " "
        assert tok.itos[ids[3]] == "p"

    def test_unknown_char_maps_to_unk(self):
        tok = common.CharTokenizer.build(["abc"])
        enc = tok.encode(["ab中c"], max_len=16)
        assert enc["input_ids"][0][3] == common.CharTokenizer.UNK  # '中' 不在词表

    def test_truncation_respects_max_len(self):
        tok = common.CharTokenizer.build(["abcdefg"])
        enc = tok.encode(["abcdefg"], max_len=5)
        assert len(enc["input_ids"][0]) == 5  # CLS + 3 字符 + SEP

    def test_save_load_roundtrip(self, tmp_path):
        tok = common.CharTokenizer.build(["你好世界"])
        p = tmp_path / "char_tokenizer.json"
        tok.save(p)
        tok2 = common.CharTokenizer.load(p)
        assert tok2.vocab_size == tok.vocab_size
        assert tok2.encode(["你好世界"], max_len=8) == tok.encode(["你好世界"], max_len=8)


# ---------------------------------------------------------------- spans <-> BIO

class TestSpansBio:
    def test_hf_style_wordpieces(self):
        # 模拟 HF fast tokenizer 输出（'p' '##y' '##test' 覆盖 (2,8)）
        offsets = [(0, 0), (0, 1), (2, 3), (3, 4), (4, 8), (9, 10), (0, 0)]
        tags = common.spans_to_bio(offsets, [(2, 8)])
        assert tags == ["O", "O", "B", "I", "I", "O", "O"]
        assert common.bio_to_char_spans(tags, offsets) == [(2, 8)]

    def test_adjacent_mentions_roundtrip(self):
        # 相邻同技能提及（无分隔符）：Python(0,6) Java(6,10) Python(10,16)
        text = "PythonJavaPython"
        tok = common.CharTokenizer.build([text])
        enc = tok.encode([text], max_len=32)
        offsets = [tuple(x) for x in enc["offset_mapping"][0]]
        spans = [(0, 6), (6, 10), (10, 16)]
        tags = common.spans_to_bio(offsets, spans)
        # CLS(O) + B I*5 + B I*3 + B I*5 + SEP(O)
        assert tags == [
            "O", "B", "I", "I", "I", "I", "I", "B", "I", "I", "I", "B", "I", "I", "I", "I", "I", "O",
        ]
        assert common.bio_to_char_spans(tags, offsets) == spans

    def test_adjacent_identical_skill_mentions(self):
        # 同技能两次提及紧挨：PythonPython -> [(0,6),(6,12)]
        text = "PythonPython"
        tok = common.CharTokenizer.build([text])
        offsets = [tuple(x) for x in tok.encode([text], max_len=16)["offset_mapping"][0]]
        spans = [(0, 6), (6, 12)]
        tags = common.spans_to_bio(offsets, spans)
        assert common.bio_to_char_spans(tags, offsets) == spans

    def test_overlapping_free_and_empty(self):
        offsets = [(0, 0), (0, 1), (1, 2), (0, 0)]
        assert common.spans_to_bio(offsets, []) == ["O", "O", "O", "O"]
        # 完全落在被截断之外的 span：无命中 token -> 不标注
        assert common.char_span_to_token_span(offsets, 5, 9) is None

    def test_bio_to_token_spans_orphan_i(self):
        # 解码宽容：孤立 I 视作新 span 开头
        assert common.bio_to_token_spans(["O", "I", "I", "O"]) == [(1, 3)]
        assert common.bio_to_token_spans(["B", "I", "B"]) == [(0, 2), (2, 3)]


# ---------------------------------------------------------------- tiny 模型 forward

class TestSkillModel:
    def _model(self, vocab=60):
        torch.manual_seed(0)
        return model_mod.SkillModel(model_mod.build_tiny_backbone(vocab))

    def test_forward_shapes(self):
        m = self._model()
        ids = torch.randint(4, 60, (2, 12))
        mask = torch.ones(2, 12, dtype=torch.long)
        out = m(input_ids=ids, attention_mask=mask)
        assert out["token_logits"].shape == (2, 12, 3)  # BIO 3 类
        assert out["context_logits"] is None
        assert out["hidden"].shape == (2, 12, 128)

    def test_forward_with_teacher_forcing_spans(self):
        m = self._model()
        ids = torch.randint(4, 60, (2, 12))
        mask = torch.ones(2, 12, dtype=torch.long)
        spans = [[(1, 3), (5, 7)], [(2, 6)]]
        out = m(input_ids=ids, attention_mask=mask, spans=spans)
        assert out["context_logits"].shape == (3, 5)  # 3 个提及，5 类语境
        assert out["token_logits"].shape == (2, 12, 3)

    def test_context_head_empty_spans(self):
        m = self._model()
        ids = torch.randint(4, 60, (1, 8))
        mask = torch.ones(1, 8, dtype=torch.long)
        out = m(input_ids=ids, attention_mask=mask)
        logits = m.context_logits_for_spans(out["hidden"], [[]])
        assert logits.shape == (0, 5)

    def test_ckpt_save_load_roundtrip(self, tmp_path):
        m = self._model()
        config = {
            "mode": "smoke", "system_name": "smoke_random", "tokenizer": "char",
            "backbone": "tiny", "vocab_size": 60, "max_len": 32,
            "bio_tags": common.BIO_TAGS, "context_labels": common.CONTEXT_LABELS,
            "seed": 42, "created_at": "test",
        }
        model_mod.save_checkpoint(m, tmp_path, config)
        m2, cfg2 = model_mod.load_checkpoint(tmp_path)
        ids = torch.randint(4, 60, (1, 8))
        mask = torch.ones(1, 8, dtype=torch.long)
        m.eval(); m2.eval()
        with torch.no_grad():
            o1 = m(input_ids=ids, attention_mask=mask)["token_logits"]
            o2 = m2(input_ids=ids, attention_mask=mask)["token_logits"]
        assert torch.allclose(o1, o2)
        assert cfg2["system_name"] == "smoke_random"


# ---------------------------------------------------------------- 训练循环（玩具数据，非完整训练）

def _toy_samples():
    return [
        {
            "id": "toy-1", "family": "fam-a", "source": "synthetic",
            "label_provenance": "template_auto",
            "text": "用 pytest 做回归测试。",
            "mentions": [
                {"skill": "pytest", "start": 2, "end": 8, "label": "explicit_use",
                 "evidence_sentence": "用 pytest 做回归测试。"}
            ],
        },
        {
            "id": "toy-2", "family": "fam-b", "source": "synthetic",
            "label_provenance": "template_auto",
            "text": "计划学习 Kubernetes。",
            "mentions": [
                {"skill": "Kubernetes", "start": 5, "end": 15, "label": "future_plan",
                 "evidence_sentence": "计划学习 Kubernetes。"}
            ],
        },
        {
            "id": "toy-3", "family": "fam-c", "source": "synthetic",
            "label_provenance": "template_auto",
            "text": "没有用过 Docker，团队里有人负责 Scala。",
            "mentions": [
                {"skill": "Docker", "start": 5, "end": 11, "label": "explicit_negation",
                 "evidence_sentence": "没有用过 Docker，团队里有人负责 Scala。"},
                {"skill": "Scala", "start": 22, "end": 27, "label": "other",
                 "evidence_sentence": "没有用过 Docker，团队里有人负责 Scala。"},
            ],
        },
    ]


class TestTrainRun:
    def test_smoke_toy_training_end_to_end(self, tmp_path):
        samples = _toy_samples()
        tokenizer = common.CharTokenizer.build([s["text"] for s in samples])
        common.set_seed(42)
        backbone = model_mod.build_tiny_backbone(tokenizer.vocab_size)
        log = train_mod.train_run(
            "smoke", samples, samples, tokenizer, backbone,
            seed=42, epochs=2, batch_size=2, lr=1e-3, max_len=32,
            outdir=tmp_path, model_name=None,
        )
        # 日志字段（§12 复现要求）
        for key in ("mode", "system_name", "seed", "epochs", "lr", "per_epoch", "duration_seconds"):
            assert key in log
        assert log["system_name"] == "smoke_random" and log["seed"] == 42
        assert len(log["per_epoch"]) == 2
        for ep in log["per_epoch"]:
            assert ep["train_loss"] == ep["train_loss"]  # 非 NaN
            assert ep["train_span_loss"] >= 0
        assert log["data"]["train_mentions"]["n_span_mentions"] == 4
        # ckpt 产物
        ckpt = tmp_path / "smoke_ckpt"
        assert (ckpt / "config.json").exists() and (ckpt / "model.pt").exists()
        assert (ckpt / "char_tokenizer.json").exists()
        assert (tmp_path / "smoke_train_log.json").exists()
        # smoke 走 last_epoch 选型
        assert log["model_selection"]["criterion"] == "last_epoch"

    def test_resumeft_devloss_selection_without_evaluator(self, tmp_path):
        samples = _toy_samples()
        tokenizer = common.CharTokenizer.build([s["text"] for s in samples])
        common.set_seed(42)
        backbone = model_mod.build_tiny_backbone(tokenizer.vocab_size)
        log = train_mod.train_run(
            "resumeft", samples, samples, tokenizer, backbone,
            seed=42, epochs=2, batch_size=2, lr=1e-3, max_len=32,
            outdir=tmp_path, model_name="toy-bert",
            evaluator_fn=None, evaluator_note="evaluation.metrics 不可导入（测试注入）",
        )
        # 评测组模块不可用 -> 退化为 dev loss 选型并记录（任务书要求）
        sel = log["model_selection"]
        assert sel["criterion"] == "dev_loss"
        assert sel["evaluator_available"] is False
        assert "不可导入" in sel["evaluator_note"]
        assert "dev_e2e_f1" not in log["per_epoch"][0]
        assert all("dev_loss" in ep for ep in log["per_epoch"])

    def test_train_only_span_when_no_labels(self, tmp_path):
        # jobft 形态：仅边界监督（无 label）-> 语境头不参与损失
        samples = [
            {"id": "j-1", "source": "synthetic_proxy", "text": "需要熟悉 Java 和 SQL。",
             "mentions": [{"skill": "Java", "start": 5, "end": 9}, {"skill": "SQL", "start": 10, "end": 13}]},
        ]
        tokenizer = common.CharTokenizer.build([s["text"] for s in samples])
        common.set_seed(42)
        backbone = model_mod.build_tiny_backbone(tokenizer.vocab_size)
        log = train_mod.train_run(
            "jobft", samples, None, tokenizer, backbone,
            seed=42, epochs=1, batch_size=1, lr=1e-3, max_len=32,
            outdir=tmp_path, model_name="toy-bert",
        )
        assert log["data"]["train_mentions"]["n_span_mentions"] == 2
        assert log["data"]["train_mentions"]["n_ctx_mentions"] == 0
        assert log["per_epoch"][0]["train_ctx_loss"] == 0.0
        assert log["model_selection"]["criterion"] == "last_epoch"


# ---------------------------------------------------------------- 预测记录 schema（PROTOCOL §7）

class TestPredictSchema:
    def _biased_model_ckpt(self, tmp_path):
        """tiny 随机模型 + token_head 偏置 B（保证产出非空预测），存为 smoke ckpt。"""
        samples = _toy_samples()
        tokenizer = common.CharTokenizer.build([s["text"] for s in samples])
        common.set_seed(42)
        model = model_mod.SkillModel(model_mod.build_tiny_backbone(tokenizer.vocab_size))
        with torch.no_grad():  # 让每个实 token 都预测 B（每字符一个 span）
            model.token_head.bias.copy_(torch.tensor([-5.0, 5.0, -5.0]))
        ckpt_dir = tmp_path / "smoke_ckpt"
        config = {
            "mode": "smoke", "system_name": "smoke_random", "tokenizer": "char",
            "backbone": "tiny", "vocab_size": tokenizer.vocab_size, "max_len": 32,
            "bio_tags": common.BIO_TAGS, "context_labels": common.CONTEXT_LABELS,
            "seed": 42, "created_at": "test",
        }
        model_mod.save_checkpoint(model, ckpt_dir, config)
        tokenizer.save(ckpt_dir / "char_tokenizer.json")
        return ckpt_dir

    def test_records_conform_protocol(self, tmp_path):
        ckpt_dir = self._biased_model_ckpt(tmp_path)
        model, config = model_mod.load_checkpoint(ckpt_dir)
        tokenizer = common.CharTokenizer.load(ckpt_dir / "char_tokenizer.json")
        samples = _toy_samples()
        records, ms = predict_mod.run_inference(
            model, tokenizer, samples, "smoke_random", max_len=32
        )
        assert records, "偏置模型应产出非空预测"
        assert len(ms) == len(samples) and all(x > 0 for x in ms)
        predict_mod.validate_records(records, samples)  # 不抛异常即通过
        for r in records:
            text = next(s["text"] for s in samples if s["id"] == r["doc_id"])
            assert set(r.keys()) == {
                "doc_id", "skill", "start", "end", "label", "evidence_sentence", "system"
            }
            assert r["system"] == "smoke_random"
            assert r["label"] in common.CONTEXT_LABELS
            assert 0 <= r["start"] < r["end"] <= len(text)
            assert r["skill"] == text[r["start"] : r["end"]]
            assert r["evidence_sentence"] in text
            # 证据句包含提及（§1：evidence_sentence 为包含该提及的最小完整原句）
            assert r["skill"] in r["evidence_sentence"]

    def test_timing_payload(self, tmp_path):
        ckpt_dir = self._biased_model_ckpt(tmp_path)
        model, _ = model_mod.load_checkpoint(ckpt_dir)
        tokenizer = common.CharTokenizer.load(ckpt_dir / "char_tokenizer.json")
        _, ms = predict_mod.run_inference(model, tokenizer, _toy_samples(), "smoke_random", max_len=32)
        p = tmp_path / "timing_smoke_random.json"
        predict_mod.write_timing(p, "smoke_random", ms)
        data = json.loads(p.read_text(encoding="utf-8"))
        assert data["n_samples"] == 3 and len(data["per_sample_ms"]) == 3
        assert data["mean_ms"] > 0 and data["p95_ms"] >= data["mean_ms"] * 0.95
        assert data["system"] == "smoke_random"
        assert "torch" in data["env"] if "env" in data else True

    def test_main_rejects_when_rule_context_missing(self, tmp_path):
        """jobft 预测在 rule_context 缺失时必须报错提示（不得静默）。"""
        try:
            importlib.import_module("ml.experiments.rule_context")
            pytest.skip("基线组已交付 rule_context，缺省报错路径不再触发")
        except ImportError:
            pass
        with pytest.raises(RuntimeError, match="rule_context"):
            predict_mod.resolve_rule_labeler()
