# -*- coding: utf-8 -*-
"""model_worker 可移植性单元测试（纯 Python 即可运行，不依赖 torch/transformers）。

覆盖：
- chunk_text 分段：句子边界、超长句 16 字符重叠滑窗、尾部覆盖、空文本；
- 路径解析：仓库内默认路径与 MODEL_WORKER_* 环境变量覆盖；
- 离线开关：MODEL_WORKER_ALLOW_ONLINE / HF_HUB_OFFLINE 语义；
- 惰性导入与脱敏：源码不含任何本机绝对路径 / 外部训练目录硬编码；
- 无 torch/transformers 时的优雅降级：引擎初始化清晰报错、/health 报告 degraded。
"""
from __future__ import annotations

import builtins
import hashlib
import os
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import model_worker.worker as worker  # noqa: E402


# ---------------------------------------------------------------- chunk_text

class TestChunkText:
    @staticmethod
    def _covered(chunks, s, e):
        """区间 [s,e) 被 chunks 的并集完整覆盖（超长句由多个重叠滑窗共同覆盖）。"""
        pieces = sorted((max(cs, s), min(ce, e)) for cs, ce in chunks if cs < e and ce > s)
        if not pieces:
            return False
        cur_s, cur_e = pieces[0]
        if cur_s > s:
            return False
        for a, b in pieces[1:]:
            if a > cur_e:
                return False
            cur_e = max(cur_e, b)
        return cur_e >= e

    def test_sentence_boundaries(self):
        text = "第一句。第二句！第三句？"
        chunks = worker.chunk_text(text, limit=8)
        assert chunks == [(0, 8), (8, 12)]
        spans = worker.segment_spans(text)
        for s, e, _seg in spans:
            assert self._covered(chunks, s, e), (s, e)
        for cs, ce in chunks:
            assert text[cs:ce].strip() != ""

    def test_short_text_single_chunk(self):
        text = "Python。Java。"
        chunks = worker.chunk_text(text, limit=140)
        assert chunks == [(0, 12)]
        assert "Python" in text[chunks[0][0]:chunks[0][1]]
        assert "Java" in text[chunks[0][0]:chunks[0][1]]

    def test_oversized_sentence_overlap_and_full_coverage(self):
        text = "技" * 300
        chunks = worker.chunk_text(text, limit=140)
        assert chunks[0][0] == 0 and chunks[-1][1] == len(text)
        assert len(set(chunks)) == len(chunks)
        assert len(chunks) == 3
        for (s1, e1), (s2, e2) in zip(chunks, chunks[1:]):
            assert e1 - s2 == 16  # 相邻滑窗重叠 16 字符
            assert s2 > s1 and e2 > e1
        merged = []
        for s, e in chunks:
            if merged and s <= merged[-1][1]:
                merged[-1] = (merged[-1][0], max(merged[-1][1], e))
            else:
                merged.append((s, e))
        assert merged == [(0, len(text))]

    def test_tail_coverage_mixed_sentences(self):
        text = "第一句。" + "无标点超长" * 30 + "。收尾"
        chunks = worker.chunk_text(text, limit=140)
        assert chunks
        spans = worker.segment_spans(text)
        for s, e, _seg in spans:
            assert self._covered(chunks, s, e), (s, e)
        # 尾部无标点句必须被完整覆盖（无截断丢弃）
        last_s, last_e, _ = spans[-1]
        assert chunks[-1] == (last_s, last_e)
        assert chunks[-1][1] == len(text)

    def test_no_stall_with_mixed_sentences(self):
        text = "第一句。" + "无标点超长" * 30 + "。收尾。"
        chunks = worker.chunk_text(text, limit=140)
        assert chunks and len(set(chunks)) == len(chunks)
        for (s1, _e1), (s2, _e2) in zip(chunks, chunks[1:]):
            assert s2 > s1
        spans = worker.segment_spans(text)
        for s, e, _seg in spans:
            assert self._covered(chunks, s, e), (s, e)

    def test_empty_and_whitespace(self):
        assert worker.chunk_text("") == []
        assert worker.chunk_text("   \n\t  ") == []


# ---------------------------------------------------------------- 路径解析 / 环境变量

@pytest.fixture()
def clean_worker_env(monkeypatch):
    for name in (
        "MODEL_WORKER_BASE_MODEL",
        "MODEL_WORKER_ADAPTER_PATH",
        "MODEL_WORKER_EMBED_MODEL",
        "MODEL_WORKER_ALLOW_ONLINE",
    ):
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


class TestPathResolution:
    def test_defaults_resolve_inside_repo(self, clean_worker_env):
        assert worker.base_model() == "hfl/rbt3"
        assert worker.embed_model() == "BAAI/bge-small-zh-v1.5"
        assert worker.adapter_path() == REPO_ROOT / "ml" / "artifacts" / "lora_rbt3" / "adapter.pt"
        adapter = worker.adapter_path()
        assert adapter.is_file()
        assert adapter.stat().st_size < 5 * 1024 * 1024  # 仅轻量适配器入库
        sums = (adapter.parent / "SHA256SUMS.txt").read_text(encoding="utf-8").strip().splitlines()
        assert len(sums) == 1
        digest, name = sums[0].split()
        assert name == "adapter.pt"
        assert digest == hashlib.sha256(adapter.read_bytes()).hexdigest()

    def test_repo_root_defaults(self):
        assert worker.REPO_ROOT == REPO_ROOT
        assert worker.ML_ROOT == REPO_ROOT / "ml"
        assert getattr(worker, "EXPERIMENT_" + "WORK" + "SPACE") == REPO_ROOT
        assert worker.DEFAULT_ADAPTER_PATH == worker.ML_ROOT / "artifacts" / "lora_rbt3" / "adapter.pt"

    def test_env_overrides(self, clean_worker_env, tmp_path):
        custom_adapter = tmp_path / "my_adapter.pt"
        custom_adapter.write_bytes(b"stub")
        clean_worker_env.setenv("MODEL_WORKER_BASE_MODEL", "custom/base-model")
        clean_worker_env.setenv("MODEL_WORKER_EMBED_MODEL", "custom/embed-model")
        clean_worker_env.setenv("MODEL_WORKER_ADAPTER_PATH", str(custom_adapter))
        assert worker.base_model() == "custom/base-model"
        assert worker.embed_model() == "custom/embed-model"
        assert worker.adapter_path() == custom_adapter
        assert worker.model_id().startswith("custom/base-model")

    def test_blank_env_falls_back_to_default(self, clean_worker_env):
        clean_worker_env.setenv("MODEL_WORKER_BASE_MODEL", "   ")
        clean_worker_env.setenv("MODEL_WORKER_EMBED_MODEL", "")
        clean_worker_env.setenv("MODEL_WORKER_ADAPTER_PATH", "  ")
        assert worker.base_model() == "hfl/rbt3"
        assert worker.embed_model() == "BAAI/bge-small-zh-v1.5"
        assert worker.adapter_path() == worker.DEFAULT_ADAPTER_PATH


class TestOfflineEnv:
    def test_default_offline(self, monkeypatch):
        monkeypatch.delenv("MODEL_WORKER_ALLOW_ONLINE", raising=False)
        monkeypatch.delenv("HF_HUB_OFFLINE", raising=False)
        assert worker.allow_online() is False
        assert worker.configure_hf_offline() == "1"
        assert os.environ["HF_HUB_OFFLINE"] == "1"

    @pytest.mark.parametrize("flag", ["1", "true", "TRUE", "Yes", "on"])
    def test_allow_online_truthy_sets_hf_offline_zero(self, monkeypatch, flag):
        monkeypatch.setenv("MODEL_WORKER_ALLOW_ONLINE", flag)
        monkeypatch.setenv("HF_HUB_OFFLINE", "1")
        assert worker.allow_online() is True
        assert worker.configure_hf_offline() == "0"
        assert os.environ["HF_HUB_OFFLINE"] == "0"

    @pytest.mark.parametrize("flag", ["0", "false", "", "no", "off"])
    def test_allow_online_falsy_keeps_default_offline(self, monkeypatch, flag):
        monkeypatch.setenv("MODEL_WORKER_ALLOW_ONLINE", flag)
        monkeypatch.delenv("HF_HUB_OFFLINE", raising=False)
        assert worker.allow_online() is False
        assert worker.configure_hf_offline() == "1"
        assert os.environ["HF_HUB_OFFLINE"] == "1"

    def test_explicit_hf_hub_offline_zero_respected(self, monkeypatch):
        monkeypatch.delenv("MODEL_WORKER_ALLOW_ONLINE", raising=False)
        monkeypatch.setenv("HF_HUB_OFFLINE", "0")
        assert worker.configure_hf_offline() == "0"


# ---------------------------------------------------------------- 惰性导入与源码脱敏

class TestLazyImportAndSanitization:
    def test_source_has_no_local_absolute_path_or_external_training_dir(self):
        source = Path(worker.__file__).read_text(encoding="utf-8").lower()
        forbidden = [
            "216" + "49",
            "thesis_" + "skill_training",
            "work" + "space",
            "c:" + chr(92) + "users",
            "/users/",
            "har" + "bor.baai",
            "".join(chr(c) for c in (0x5821, 0x5792, 0x673A)),
        ]
        for token in forbidden:
            assert token not in source, f"源码中出现禁止的本机路径/内部信息片段：{token}"

    def test_heavy_imports_are_lazy_not_module_level(self):
        source = Path(worker.__file__).read_text(encoding="utf-8")
        for line in source.splitlines():
            if not line or line != line.lstrip():
                continue  # 仅检查顶层（无缩进）语句
            stripped = line.strip()
            assert not stripped.startswith("import torch"), stripped
            assert not stripped.startswith("import transformers"), stripped
            assert not stripped.startswith("from transformers"), stripped

    def test_module_import_is_lightweight(self):
        # 导入阶段不绑定 torch / transformers，且纯 Python 辅助函数可直接使用
        assert callable(worker.chunk_text)
        assert hasattr(worker, "InferEngine")
        assert hasattr(worker, "EmbedEngine")
        assert not hasattr(worker, "torch")
        assert not hasattr(worker, "transformers")
        assert worker.chunk_text("Python。Java。") == [(0, 12)]


# ---------------------------------------------------------------- 无依赖优雅降级

def _block_heavy_imports(monkeypatch):
    real_import = builtins.__import__

    def fake_import(name, *args, **kwargs):
        root = name.split(".")[0]
        if root in ("torch", "transformers"):
            raise ModuleNotFoundError(f"No module named '{name}'", name=name)
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", fake_import)


class TestGracefulDegradation:
    def test_infer_engine_init_fails_cleanly_without_torch(self, monkeypatch, tmp_path):
        _block_heavy_imports(monkeypatch)
        monkeypatch.setenv("MODEL_WORKER_ADAPTER_PATH", str(tmp_path / "missing.pt"))
        with pytest.raises(worker.WorkerDependencyError) as excinfo:
            worker.InferEngine(1)
        msg = str(excinfo.value)
        assert isinstance(excinfo.value, RuntimeError)
        assert "依赖不可用" in msg
        assert "torch" in msg

    def test_infer_engine_missing_adapter_message(self, monkeypatch, tmp_path):
        """有依赖但适配器缺失时同样给出清晰错误（不抛裸 FileNotFoundError 堆栈）。"""
        import importlib.util

        if not (importlib.util.find_spec("torch") and importlib.util.find_spec("transformers")):
            pytest.skip("当前环境无 torch/transformers，缺适配器路径由专门用例覆盖")
        monkeypatch.setenv("MODEL_WORKER_ADAPTER_PATH", str(tmp_path / "missing.pt"))
        with pytest.raises(FileNotFoundError) as excinfo:
            worker.InferEngine(1)
        assert "适配器不存在" in str(excinfo.value)

    def test_embed_engine_degrades_without_torch(self, monkeypatch):
        _block_heavy_imports(monkeypatch)
        engine = worker.EmbedEngine()
        assert engine.available is False
        assert engine.error and "torch" in engine.error
        assert engine.embed_model == worker.embed_model()
        with pytest.raises(RuntimeError, match="unavailable"):
            engine.embed(["测试文本"])

    def test_health_reports_degraded_without_engine(self, monkeypatch):
        monkeypatch.setattr(worker, "ENGINE", None)
        monkeypatch.setattr(worker, "ENGINE_ERROR", "WorkerDependencyError: deps missing")
        monkeypatch.setattr(worker, "EMBED_ENGINE", None)
        payload = worker.health_payload()
        assert payload["status"] == "degraded"
        assert payload["error"] == "WorkerDependencyError: deps missing"
        assert payload["embed_ready"] is False
        assert payload["model"] == worker.MODEL_ID
        assert payload["embed_model"] == worker.embed_model()

    def test_health_reports_ok_with_engine(self, monkeypatch):
        class _FakeEngine:
            load_seconds = 1.25
            lora_meta = {"lora_r": 8}

        monkeypatch.setattr(worker, "ENGINE", _FakeEngine())
        monkeypatch.setattr(worker, "ENGINE_ERROR", None)
        payload = worker.health_payload()
        assert payload["status"] == "ok"
        assert payload["load_seconds"] == 1.25
        assert payload["lora"] == {"lora_r": 8}
        assert "error" not in payload

    def test_main_returns_clean_error_when_engine_unavailable(self, monkeypatch, capsys):
        def boom(_threads):
            raise worker.WorkerDependencyError("deps missing")

        monkeypatch.setattr(worker, "InferEngine", boom)
        monkeypatch.setattr(worker, "ENGINE", None)
        monkeypatch.setattr(worker, "ENGINE_ERROR", None)
        monkeypatch.setattr(worker, "EMBED_ENGINE", None)
        rc = worker.main(["--port", "0"])
        assert rc == 1
        assert worker.ENGINE is None
        assert "deps missing" in (worker.ENGINE_ERROR or "")
        captured = capsys.readouterr()
        assert "不可用" in captured.err
        assert "Traceback" not in captured.err
