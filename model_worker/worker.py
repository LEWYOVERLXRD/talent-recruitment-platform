# -*- coding: utf-8 -*-
"""本机技能抽取 worker：固定基座 hfl/rbt3 + LoRA 适配器（实验资产只读复用）。

- 进程独立于平台后端（回环 127.0.0.1:8766，与彩排实例端口不同）；
- 离线（HF_HUB_OFFLINE=1）加载一次基座与适配器，torch 限线程；
- 长简历按原文句子分段推理（覆盖尾部，不截断丢弃），偏移映射回全文；
- 单线程 HTTPServer：串行推理，避免并发前向。

用法（全局 Python，工作区任一目录）：
  python model_worker/worker.py --port 8766 --threads 4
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

# 离线加载（本地 HF 缓存）；须在 import transformers 前设置
os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

# 只读复用实验工作区资产（基座构建、LoRA 封装、推理实现）
EXPERIMENT_WORKSPACE = Path(r"C:\Users\21649\Desktop\workspace\thesis_skill_training")
ADAPTER_PATH = EXPERIMENT_WORKSPACE / "lora_compare" / "artifacts" / "lora_ckpt" / "adapter.pt"
BASE_MODEL = "hfl/rbt3"  # 本地缓存快照 0aa0527f…bf75c，与训练时同一底座
MAX_LEN = 160            # 与训练/预注册一致（tokens）
CHUNK_CHAR_LIMIT = 140   # 单段字符上限（中文≈1字1token，留特殊位余量）
MODEL_ID = "hfl/rbt3+lora-r8-alpha16(thesis-lora-compare)"

# 本机 BGE 中文向量编码（离线缓存加载；缺缓存时优雅降级，不影响 /infer）
EMBED_MODEL = "BAAI/bge-small-zh-v1.5"
EMBED_MAX_LEN = 512            # 向量编码 token 上限（与 BGE 官方一致）
EMBED_CACHE_MAX = 2048          # 进程内 LRU 向量缓存上限（条）
EMBED_QUERY_PREFIX = "为这个句子生成表示以用于检索相关文章："

sys.path.insert(0, str(EXPERIMENT_WORKSPACE))

import torch  # noqa: E402

from experiments.common import segment_spans  # noqa: E402
from experiments.model import build_pretrained_backbone  # noqa: E402
from experiments.predict import run_inference  # noqa: E402
from lora_compare.lora_model import build_lora_model, load_adapter  # noqa: E402


def chunk_text(text: str, limit: int = CHUNK_CHAR_LIMIT) -> list[tuple[int, int]]:
    """按原文句子边界分段：连续句子拼段直到超限；超长单句按带 16 字符重叠的滑窗切片。

    保证：(1) 每个句子都落在某段内（尾部覆盖，无截断丢弃）；(2) 段是原文的连续切片；
    (3) 超长句的相邻滑窗片重叠 16 字符，避免技能名被硬切断裂。
    """
    chunks: list[tuple[int, int]] = []
    cur_s: int | None = None
    cur_e = 0
    for s, e, _seg in segment_spans(text):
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


class InferEngine:
    """模型容器：离线加载一次；推理串行。"""

    def __init__(self, threads: int):
        t0 = time.perf_counter()
        torch.set_num_threads(max(1, threads))
        from transformers import AutoTokenizer

        self.tokenizer = AutoTokenizer.from_pretrained(BASE_MODEL, use_fast=True)
        self.model, meta = build_lora_model(lambda: build_pretrained_backbone(BASE_MODEL))
        load_adapter(self.model, ADAPTER_PATH)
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
            records, _ = run_inference(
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
            "model": MODEL_ID,
            "mentions": mentions,
            "n_chunks": len(chunks),
            "text_chars": len(text),
            "elapsed_ms": round((time.perf_counter() - t0) * 1000, 3),
        }


ENGINE: InferEngine | None = None


class EmbedEngine:
    """本机 BGE 中文向量编码引擎：离线加载一次；缺缓存/缺依赖优雅降级，绝不阻塞 /infer 启动。"""

    def __init__(self):
        t0 = time.perf_counter()
        self.available = False
        self.error: str | None = None
        self.dim: int | None = None
        self.load_seconds: float | None = None
        # sha256(text) -> 向量 的 LRU 缓存（有序字典，上限 EMBED_CACHE_MAX）
        self._cache: collections.OrderedDict[str, list[float]] = collections.OrderedDict()
        try:
            from transformers import AutoModel, AutoTokenizer

            self.tokenizer = AutoTokenizer.from_pretrained(EMBED_MODEL, local_files_only=True)
            self.model = AutoModel.from_pretrained(EMBED_MODEL, local_files_only=True)
            self.model.eval()
            warm = self.embed(["预热"], is_query=False)  # 冷启动预热（不计入请求耗时）
            self.dim = len(warm["vectors"][0]) if warm.get("vectors") else None
            self.load_seconds = round(time.perf_counter() - t0, 3)
            self.available = True
        except Exception as error:  # 本机缺 BGE 缓存等任何失败都只降级，不抛出
            self.error = f"{type(error).__name__}: {error}"

    def _encode_batch(self, texts: list[str]) -> list[list[float]]:
        inputs = self.tokenizer(texts, max_length=EMBED_MAX_LEN, truncation=True,
                                padding=True, return_tensors="pt")
        with torch.no_grad():
            out = self.model(**inputs)
        cls = out.last_hidden_state[:, 0]  # CLS pooling
        cls = torch.nn.functional.normalize(cls, p=2, dim=1)  # L2 归一化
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
            "model": EMBED_MODEL,
            "dim": self.dim,
            "vectors": vectors,
            "cache_hits": len(texts) - len(pending),
            "elapsed_ms": round((time.perf_counter() - t0) * 1000, 3),
        }


EMBED_ENGINE: EmbedEngine | None = None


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
            self._send(200, {"status": "ok", "model": MODEL_ID,
                             "load_seconds": ENGINE.load_seconds, "lora": ENGINE.lora_meta,
                             "embed_ready": bool(EMBED_ENGINE and EMBED_ENGINE.available),
                             "embed_model": EMBED_MODEL,
                             "embed_dim": getattr(EMBED_ENGINE, "dim", None),
                             "embed_load_seconds": getattr(EMBED_ENGINE, "load_seconds", None)})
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


def main() -> int:
    global ENGINE, EMBED_ENGINE
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8766)
    ap.add_argument("--threads", type=int, default=4)
    args = ap.parse_args()
    print(f"[worker] 加载模型（threads={args.threads}）…", flush=True)
    ENGINE = InferEngine(args.threads)
    print(f"[worker] 模型就绪：{MODEL_ID}，加载 {ENGINE.load_seconds}s，适配器 {ADAPTER_PATH}", flush=True)
    EMBED_ENGINE = EmbedEngine()  # 缺 BGE 缓存时仅降级记录，不阻塞启动
    if EMBED_ENGINE.available:
        print(f"[worker] 向量引擎就绪：{EMBED_MODEL}，dim={EMBED_ENGINE.dim}，"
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
