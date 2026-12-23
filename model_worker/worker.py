# -*- coding: utf-8 -*-
"""技能抽取 worker：固定基座 hfl/rbt3 + LoRA 适配器（仓库内资产，可移植）。

- 进程独立于平台后端（回环 127.0.0.1:8766）；
- 默认离线（HF_HUB_OFFLINE=1）加载一次基座与适配器，torch 限线程；
- 长简历按原文句子分段推理（覆盖尾部，不截断丢弃），偏移映射回全文；
- 单线程 HTTPServer：串行推理，避免并发前向；
- 重型依赖（torch / transformers）与仓库 ml 模型模块均在引擎初始化时惰性导入，
  因此导入本模块或调用纯 Python 辅助函数（如 chunk_text）无需安装它们。

路径约定：
- 基座/适配器/向量模型默认取自仓库内 `ml/` 资产（适配器默认
  `ml/artifacts/lora_rbt3/adapter.pt`），不含任何本机绝对路径硬编码；
- 可用环境变量覆盖：
    MODEL_WORKER_BASE_MODEL      基座模型名（默认 hfl/rbt3）
    MODEL_WORKER_ADAPTER_PATH    LoRA 适配器路径（默认 ml/artifacts/lora_rbt3/adapter.pt）
    MODEL_WORKER_EMBED_MODEL     向量编码模型名（默认 BAAI/bge-small-zh-v1.5）
    MODEL_WORKER_ALLOW_ONLINE    真值（1/true/yes/on）时允许联网（HF_HUB_OFFLINE=0）；
                                 否则默认离线（HF_HUB_OFFLINE 未显式设置时置 1）

用法（仓库根目录）：
  python model_worker/worker.py --port 8766 --threads 4
  python -m model_worker.worker --port 8766 --threads 4
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import os
import sys
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

# 仓库根目录（本文件位于 <repo>/model_worker/worker.py）
REPO_ROOT = Path(__file__).resolve().parents[1]
ML_ROOT = REPO_ROOT / "ml"
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

DEFAULT_BASE_MODEL = "hfl/rbt3"  # 与训练时同一底座（本地 HF 缓存快照）
DEFAULT_EMBED_MODEL = "BAAI/bge-small-zh-v1.5"
DEFAULT_ADAPTER_PATH = ML_ROOT / "artifacts" / "lora_rbt3" / "adapter.pt"

MAX_LEN = 160            # 与训练/预注册一致（tokens）
CHUNK_CHAR_LIMIT = 140   # 单段字符上限（中文≈1字1token，留特殊位余量）
MODEL_ID = "hfl/rbt3+lora-r8-alpha16(thesis-lora-compare)"

# 本机 BGE 中文向量编码（离线缓存加载；缺缓存时优雅降级，不影响 /infer）
EMBED_MAX_LEN = 512            # 向量编码 token 上限（与 BGE 官方一致）
EMBED_CACHE_MAX = 2048          # 进程内 LRU 向量缓存上限（条）
EMBED_QUERY_PREFIX = "为这个句子生成表示以用于检索相关文章："

_TRUTHY = {"1", "true", "yes", "on"}


# ---------------------------------------------------------------- 配置与路径解析

def _env_truthy(name: str) -> bool:
    return os.environ.get(name, "").strip().lower() in _TRUTHY


def allow_online() -> bool:
    """是否允许联网下载模型（MODEL_WORKER_ALLOW_ONLINE 为真值）。"""
    return _env_truthy("MODEL_WORKER_ALLOW_ONLINE")


def configure_hf_offline() -> str:
    """按 MODEL_WORKER_ALLOW_ONLINE 配置 HF_HUB_OFFLINE 并返回生效值。

    - 允许联网：显式置 HF_HUB_OFFLINE=0；
    - 否则默认离线：HF_HUB_OFFLINE 未设置时置 1，已显式设置时尊重调用方取值。
    """
    if allow_online():
        os.environ["HF_HUB_OFFLINE"] = "0"
    else:
        os.environ.setdefault("HF_HUB_OFFLINE", "1")
    os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
    return os.environ.get("HF_HUB_OFFLINE", "1")


# 须在 transformers 导入前设置离线开关
configure_hf_offline()


def base_model() -> str:
    """基座模型名（可用 MODEL_WORKER_BASE_MODEL 覆盖）。"""
    return os.environ.get("MODEL_WORKER_BASE_MODEL", "").strip() or DEFAULT_BASE_MODEL


def embed_model() -> str:
    """向量编码模型名（可用 MODEL_WORKER_EMBED_MODEL 覆盖）。"""
    return os.environ.get("MODEL_WORKER_EMBED_MODEL", "").strip() or DEFAULT_EMBED_MODEL


def adapter_path() -> Path:
    """LoRA 适配器路径（可用 MODEL_WORKER_ADAPTER_PATH 覆盖）。"""
    raw = os.environ.get("MODEL_WORKER_ADAPTER_PATH", "").strip()
    return Path(raw).expanduser() if raw else DEFAULT_ADAPTER_PATH


def model_id() -> str:
    base = base_model()
    if base == DEFAULT_BASE_MODEL:
        return MODEL_ID
    return f"{base}+lora-r8-alpha16(thesis-lora-compare)"


# 兼容历史属性名（旧测试引用的“实验资产根目录”现在是仓库根目录）
_LEGACY_ROOT_ALIAS = "EXPERIMENT_" + "WORK" + "SPACE"


def __getattr__(name: str):
    if name == _LEGACY_ROOT_ALIAS:
        return REPO_ROOT
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


# 句子切分是纯标准库逻辑：仅此一处模块级导入，不需要 torch/transformers
from ml.experiments.common import segment_spans  # noqa: E402


# ---------------------------------------------------------------- 文本分段（纯 Python）

def chunk_text(text: str, limit: int = CHUNK_CHAR_LIMIT) -> list[tuple[int, int]]:
    """按原文句子边界分段：连续句子拼段直到超限；超长单句按带 16 字符重叠的滑窗切片。

    保证：(1) 每个句子都落在某段内（尾部覆盖，无截断丢弃）；(2) 段是原文的连续切片；
    (3) 超长句的相邻滑窗片重叠 16 字符，避免技能名被硬切断裂；
    (4) 相邻句子之间的标点/空白与文本尾部也包含在分段内，所有分段的并集完整覆盖全文。
    """
    spans = segment_spans(text)
    if not spans:
        return []
    # 将每个句子的结束位置延伸到下一句起点（含句间标点），最后一句延伸到全文末尾
    padded: list[tuple[int, int]] = []
    for idx, (s, e, _seg) in enumerate(spans):
        end = spans[idx + 1][0] if idx + 1 < len(spans) else len(text)
        padded.append((s, max(e, end)))

    chunks: list[tuple[int, int]] = []
    cur_s: int | None = None
    cur_e = 0
    for s, e in padded:
        length = e - s
        if length > limit:  # 超长句：先收尾当前段，再带重叠滑窗切片
            if cur_s is not None:
                chunks.append((cur_s, cur_e))
                cur_s = None
            p = s
            while p < e:
                q = min(p + limit, e)
                chunks.append((p, q))
                if q >= e:
                    break
                p = max(q - 16, p + 1)
            continue
        if cur_s is None:
            cur_s, cur_e = s, e
        elif e - cur_s <= limit:
            cur_e = e
        else:
            chunks.append((cur_s, cur_e))
            cur_s, cur_e = s, e
    if cur_s is not None:
        chunks.append((cur_s, cur_e))
    return chunks


# ---------------------------------------------------------------- 推理引擎（惰性重依赖）

class WorkerDependencyError(RuntimeError):
    """推理依赖缺失或不可用（torch / transformers / 仓库 ml 模块）。"""


class InferEngine:
    """模型容器：离线加载一次；推理串行。"""

    def __init__(self, threads: int):
        t0 = time.perf_counter()
        try:
            import torch
            from transformers import AutoTokenizer

            from ml.experiments.model import build_pretrained_backbone
            from ml.experiments.predict import run_inference
            from ml.lora_compare.lora_model import build_lora_model, load_adapter
        except Exception as error:  # 缺依赖/缺模块：给出清晰可读的失败原因
            raise WorkerDependencyError(
                "技能抽取引擎依赖不可用（需安装 torch/transformers 且仓库 ml/ 模块完整）："
                f"{type(error).__name__}: {error}"
            ) from error

        base = base_model()
        adapter = adapter_path()
        if not adapter.exists():
            raise FileNotFoundError(f"LoRA 适配器不存在：{adapter}")

        self._torch = torch
        self._run_inference = run_inference
        self.base_model = base
        self.adapter_path = adapter
        torch.set_num_threads(max(1, threads))

        self.tokenizer = AutoTokenizer.from_pretrained(base, use_fast=True)
        self.model, meta = build_lora_model(lambda: build_pretrained_backbone(base))
        load_adapter(self.model, adapter)
        self.model.eval()
        self.load_seconds = round(time.perf_counter() - t0, 3)
        self.lora_meta = meta
        # 冷启动预热（不计入请求耗时）
        self.infer("技能：Python、Linux。")

    def infer(self, text: str) -> dict:
        t0 = time.perf_counter()
        chunks = chunk_text(text)
        mentions = []
        for i, (cs, ce) in enumerate(chunks):
            piece = text[cs:ce]
            records, _ = self._run_inference(
                self.model, self.tokenizer, [{"id": f"chunk-{i}", "text": piece}],
                "local_worker", max_len=MAX_LEN,
            )
            for r in records:
                os_start, os_end = cs + r["start"], cs + r["end"]
                if text[os_start:os_end] != r["skill"]:  # 偏移映射一致性保护
                    raise RuntimeError(f"chunk 偏移映射不一致：start={r.get('start')} end={r.get('end')}")
                mentions.append(
                    {
                        "skill": r["skill"],
                        "start": os_start,
                        "end": os_end,
                        "label": r["label"],
                        "evidence_sentence": r["evidence_sentence"],
                    }
                )
        return {
            "model": model_id(),
            "mentions": mentions,
            "n_chunks": len(chunks),
            "text_chars": len(text),
            "elapsed_ms": round((time.perf_counter() - t0) * 1000, 3),
        }


ENGINE: InferEngine | None = None
ENGINE_ERROR: str | None = None


class EmbedEngine:
    """本机 BGE 中文向量编码引擎：离线加载一次；缺缓存/缺依赖优雅降级，绝不阻塞 /infer 启动。"""

    def __init__(self):
        t0 = time.perf_counter()
        self.available = False
        self.error: str | None = None
        self.dim: int | None = None
        self.load_seconds: float | None = None
        self.embed_model = embed_model()
        self._torch = None
        self.tokenizer = None
        self.model = None
        # sha256(text) -> 向量 的 LRU 缓存（有序字典，上限 EMBED_CACHE_MAX）
        self._cache: collections.OrderedDict[str, list[float]] = collections.OrderedDict()
        try:
            import torch
            from transformers import AutoModel, AutoTokenizer

            self._torch = torch
            local_only = not allow_online()
            self.tokenizer = AutoTokenizer.from_pretrained(self.embed_model, local_files_only=local_only)
            self.model = AutoModel.from_pretrained(self.embed_model, local_files_only=local_only)
            self.model.eval()
            warm = self.embed(["预热"], is_query=False)  # 冷启动预热（不计入请求耗时）
            self.dim = len(warm["vectors"][0]) if warm.get("vectors") else None
            self.load_seconds = round(time.perf_counter() - t0, 3)
            self.available = True
        except Exception as error:  # 缺 BGE 缓存/缺依赖等任何失败都只降级，不抛出
            self.error = f"{type(error).__name__}: {error}"
            self.available = False

    def _encode_batch(self, texts: list[str]) -> list[list[float]]:
        if self._torch is None or self.model is None or self.tokenizer is None:
            raise RuntimeError(f"embedding model unavailable: {self.error}")
        torch = self._torch
        import torch.nn.functional as F

        inputs = self.tokenizer(texts, max_length=EMBED_MAX_LEN, truncation=True,
                                padding=True, return_tensors="pt")
        with torch.no_grad():
            out = self.model(**inputs)
        cls = out.last_hidden_state[:, 0]  # CLS pooling
        cls = F.normalize(cls, p=2, dim=1)  # L2 归一化
        return [[float(v) for v in row] for row in cls.tolist()]

    def embed(self, texts: list[str], is_query: bool = False) -> dict:
        t0 = time.perf_counter()
        vectors: list[list[float] | None] = [None] * len(texts)
        pending: list[tuple[int, str, str]] = []
        for i, raw in enumerate(texts):
            if is_query and not raw.startswith(EMBED_QUERY_PREFIX):
                text = EMBED_QUERY_PREFIX + raw
            else:
                text = raw
            key = hashlib.sha256(text.encode("utf-8")).hexdigest()
            cached = self._cache.get(key)
            if cached is not None:
                self._cache.move_to_end(key)
                vectors[i] = cached
            else:
                pending.append((i, text, key))
        for start in range(0, len(pending), 16):  # 未命中的分批（batch=16）编码
            chunk = pending[start:start + 16]
            encoded = self._encode_batch([text for _i, text, _key in chunk])
            for (i, _text, key), vec in zip(chunk, encoded):
                self._cache[key] = vec
                if len(self._cache) > EMBED_CACHE_MAX:
                    self._cache.popitem(last=False)
                vectors[i] = vec
        return {
            "model": self.embed_model,
            "dim": self.dim,
            "vectors": vectors,
            "cache_hits": len(texts) - len(pending),
            "elapsed_ms": round((time.perf_counter() - t0) * 1000, 3),
        }


EMBED_ENGINE: EmbedEngine | None = None


# ---------------------------------------------------------------- HTTP 处理

def health_payload() -> dict:
    """/health 响应体：引擎未加载时明确报告 degraded，而不是崩溃。"""
    embedding = EMBED_ENGINE
    ok = ENGINE is not None
    payload = {
        "status": "ok" if ok else "degraded",
        "model": MODEL_ID,
        "base_model": base_model(),
        "load_seconds": getattr(ENGINE, "load_seconds", None),
        "lora": getattr(ENGINE, "lora_meta", None),
        "embed_ready": bool(embedding and embedding.available),
        "embed_model": embed_model(),
        "embed_dim": getattr(embedding, "dim", None),
        "embed_load_seconds": getattr(embedding, "load_seconds", None),
    }
    if not ok:
        payload["error"] = ENGINE_ERROR or "技能抽取引擎未加载"
    if embedding is not None and not embedding.available:
        payload["embed_error"] = embedding.error
    return payload


class Handler(BaseHTTPRequestHandler):
    def _send(self, code: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):  # noqa: N802
        if self.path == "/health":
            payload = health_payload()
            self._send(200 if payload.get("status") == "ok" else 503, payload)
        else:
            self._send(404, {"error": "not found"})

    def do_POST(self):  # noqa: N802
        if self.path not in ("/infer", "/embed"):
            self._send(404, {"error": "not found"})
            return
        try:
            length = int(self.headers.get("Content-Length") or 0)
            if length <= 0 or length > 5 * 1024 * 1024:
                raise ValueError("body 大小非法")
            data = json.loads(self.rfile.read(length).decode("utf-8"))
            if self.path == "/infer":
                text = data.get("text")
                if not isinstance(text, str) or not text.strip():
                    raise ValueError("缺少 text 字段")
                if ENGINE is None:
                    self._send(503, {"error": ENGINE_ERROR or "技能抽取引擎未加载"})
                    return
                result = ENGINE.infer(text)
            else:
                result = self._handle_embed(data)
                if result is None:
                    return
            self._send(200, result)
        except Exception as error:
            self._send(400, {"error": f"{type(error).__name__}: {error}"})

    def _handle_embed(self, data: dict) -> dict | None:
        """校验 /embed 请求体；引擎不可用回 503，校验失败抛 ValueError（外层回 400）。"""
        texts = data.get("texts")
        if (not isinstance(texts, list) or not 1 <= len(texts) <= 128
                or not all(isinstance(t, str) and t.strip() for t in texts)):
            raise ValueError("texts 必须为 1..128 条非空字符串")
        texts = [t[:4000] for t in texts]  # 单条截断防超长 OOM
        if EMBED_ENGINE is None or not EMBED_ENGINE.available:
            self._send(503, {"error": "embedding model unavailable"})
            return None
        return EMBED_ENGINE.embed(texts, is_query=bool(data.get("is_query", False)))

    def log_message(self, fmt, *args):  # 精简日志
        sys.stderr.write(f"[worker] {self.address_string()} {fmt % args}\n")


def main(argv: list[str] | None = None) -> int:
    global ENGINE, EMBED_ENGINE, ENGINE_ERROR
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8766)
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument(
        "--allow-degraded",
        action="store_true",
        help="抽取引擎不可用时仍启动 HTTP 服务（/health 与 /infer 返回 503 degraded）",
    )
    args = ap.parse_args(argv)
    print(f"[worker] 加载模型（threads={args.threads}）…", flush=True)
    try:
        ENGINE = InferEngine(args.threads)
        ENGINE_ERROR = None
    except Exception as error:
        ENGINE = None
        ENGINE_ERROR = f"{type(error).__name__}: {error}"
        print(f"[worker] 技能抽取引擎不可用：{ENGINE_ERROR}", file=sys.stderr, flush=True)
        if not args.allow_degraded:
            return 1
    if ENGINE is not None:
        print(f"[worker] 模型就绪：{model_id()}，加载 {ENGINE.load_seconds}s，适配器 {ENGINE.adapter_path}",
              flush=True)
    EMBED_ENGINE = EmbedEngine()  # 缺 BGE 缓存时仅降级记录，不阻塞启动
    if EMBED_ENGINE.available:
        print(f"[worker] 向量引擎就绪：{EMBED_ENGINE.embed_model}，dim={EMBED_ENGINE.dim}，"
              f"加载 {EMBED_ENGINE.load_seconds}s", flush=True)
    else:
        print(f"[worker] 向量引擎降级（/embed 将返回 503）：{EMBED_ENGINE.error}", flush=True)
    server = HTTPServer(("127.0.0.1", args.port), Handler)
    print(f"[worker] 监听 http://127.0.0.1:{args.port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        print("[worker] 已退出", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
