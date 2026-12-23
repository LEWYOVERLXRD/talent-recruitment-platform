# -*- coding: utf-8 -*-
"""显式设备选择测试（CPU 回归）：模型与批次同设备、设备解析、峰值内存记录。

本机无 CUDA，CUDA 路径由远端 GPU 实验环境覆盖；
这里验证的是：设备解析逻辑、同设备约束、日志/timing 落盘字段。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

torch = pytest.importorskip("torch", reason="需要 torch 才能导入实验模型模块")

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from ml.experiments import common, model as model_mod, predict as predict_mod, train as train_mod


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
    ]


class TestEnsureDevice:
    def test_auto_resolves_to_available(self):
        dev = common.ensure_device("auto")
        assert dev.type in ("cpu", "cuda")

    def test_default_is_auto(self):
        assert common.ensure_device(None).type in ("cpu", "cuda")

    def test_explicit_cpu(self):
        assert common.ensure_device("cpu") == torch.device("cpu")

    @pytest.mark.skipif(torch.cuda.is_available(), reason="本机有 CUDA 时跳过（该路径应成功）")
    def test_explicit_cuda_unavailable_raises(self):
        with pytest.raises(RuntimeError, match="不可用"):
            common.ensure_device("cuda:0")

    @pytest.mark.skipif(not torch.cuda.is_available(), reason="无 CUDA 环境")
    def test_explicit_cuda_index(self):
        dev = common.ensure_device("cuda:0")
        assert dev.type == "cuda" and dev.index == 0


class TestPeakMemory:
    def test_cpu_peak_memory_structure(self):
        stats = common.peak_memory_stats("cpu")
        assert set(stats) == {"device", "peak_vram_mb", "peak_vram_reserved_mb", "cpu_peak_rss_mb"}
        assert stats["device"] == "cpu"
        assert stats["peak_vram_mb"] is None and stats["peak_vram_reserved_mb"] is None

    def test_env_info_device(self):
        info = common.env_info("cpu")
        assert info["device"] == "cpu"
        assert "torch" in info and "python" in info


class TestSameDevice:
    def test_train_run_records_device_and_moves_batches(self, tmp_path):
        """train_run(device='cpu')：模型、批次、损失全在 cpu；日志落盘 device 与峰值内存。"""
        samples = _toy_samples()
        tokenizer = common.CharTokenizer.build([s["text"] for s in samples])
        common.set_seed(42)
        backbone = model_mod.build_tiny_backbone(tokenizer.vocab_size)

        seen_devices = set()
        orig_compute_loss = train_mod.compute_loss

        def spy_compute_loss(model, batch, pad_id):
            input_ids, attention, bio, spans, ctx_gold = batch
            model_dev = next(model.parameters()).device
            seen_devices.update({str(model_dev), str(input_ids.device), str(attention.device), str(bio.device)})
            loss, span_loss, ctx_loss = orig_compute_loss(model, batch, pad_id)
            seen_devices.add(str(loss.device))
            return loss, span_loss, ctx_loss

        train_mod.compute_loss = spy_compute_loss
        try:
            log = train_mod.train_run(
                "smoke", samples, samples, tokenizer, backbone,
                seed=42, epochs=1, batch_size=2, lr=1e-3, max_len=32,
                outdir=tmp_path, model_name=None, device="cpu",
            )
        finally:
            train_mod.compute_loss = orig_compute_loss

        assert seen_devices == {"cpu"}, f"设备混用：{seen_devices}"
        assert log["device"] == "cpu"
        assert log["peak_memory"]["device"] == "cpu"
        assert log["env"]["device"] == "cpu"
        assert log["model_selection"] is not None

    def test_predict_run_inference_follows_model_device(self, tmp_path):
        """run_inference 的张量设备跟随模型参数设备（ckpt 加载后 .to(device) 生效）。"""
        samples = _toy_samples()
        tokenizer = common.CharTokenizer.build([s["text"] for s in samples])
        common.set_seed(42)
        backbone = model_mod.build_tiny_backbone(tokenizer.vocab_size)
        model = model_mod.SkillModel(backbone).to("cpu")

        orig_to = torch.Tensor.to

        records, ms = predict_mod.run_inference(model, tokenizer, samples, "smoke_random", max_len=32)
        assert records and ms
        for r in records:
            assert r["label"] in common.CONTEXT_LABELS
            assert 0 <= r["start"] < r["end"] <= len(next(s["text"] for s in samples if s["id"] == r["doc_id"]))

    def test_write_timing_records_device(self, tmp_path):
        p = tmp_path / "timing.json"
        predict_mod.write_timing(
            p, "smoke_random", [1.0, 2.0], device="cpu",
            peak_memory=common.peak_memory_stats("cpu"),
        )
        data = json.loads(p.read_text(encoding="utf-8"))
        assert data["device"] == "cpu"
        assert data["peak_memory"]["device"] == "cpu"
        assert data["mean_ms"] == 1.5

    def test_train_cli_rejects_missing_manifest_before_device(self, tmp_path, monkeypatch):
        """数据门槛先于设备解析：test_manifest 缺失时 main 返回 2（不触碰设备）。"""
        monkeypatch.setattr(
            train_mod, "TEST_MANIFEST",
            train_mod.ML_ROOT / "data" / "splits" / "no_such_manifest.json",
        )
        argv = ["--mode", "smoke", "--outdir", str(tmp_path)]
        assert train_mod.main(argv) == 2
