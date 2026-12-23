"""Shared, dependency-light utilities for the B-tier ML benchmark suite.

Only the Python standard library and numpy are required. Heavy ML libraries
(torch / transformers / peft / faiss / sentence-transformers) must always be
imported lazily inside the functions that need them.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import random
import statistics
import time
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np

BENCH_ROOT = Path(__file__).resolve().parent
REPO_ROOT = BENCH_ROOT.parents[1]

# ---------------------------------------------------------------------------
# Hashing / deterministic IO
# ---------------------------------------------------------------------------


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_text(text: str) -> str:
    return sha256_bytes(text.encode("utf-8"))


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def canonical_json(obj: Any) -> str:
    """Stable JSON rendering (sorted keys, no trailing newline)."""
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def write_json(path: Path, obj: Any) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(obj, f, ensure_ascii=False, sort_keys=True, indent=2)
        f.write("\n")


def load_json(path: Path) -> Any:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def write_jsonl(path: Path, rows: Iterable[Dict[str, Any]]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")


def load_jsonl(path: Path) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def set_all_seeds(seed: int) -> None:
    """Seed python / numpy and (if already imported) torch."""
    random.seed(seed)
    np.random.seed(seed)
    os.environ["PYTHONHASHSEED"] = str(seed)
    try:  # pragma: no cover - optional dependency
        import torch  # type: ignore

        torch.manual_seed(seed)
        if torch.cuda.is_available():
            torch.cuda.manual_seed_all(seed)
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Statistics helpers (pure python + numpy)
# ---------------------------------------------------------------------------


def prf(tp: float, fp: float, fn: float) -> Dict[str, float]:
    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) > 0 else 0.0
    return {"precision": precision, "recall": recall, "f1": f1, "tp": tp, "fp": fp, "fn": fn}


def mean_std(values: Sequence[float]) -> Dict[str, float]:
    vals = [float(v) for v in values]
    if not vals:
        return {"mean": 0.0, "std": 0.0, "n": 0}
    mean = statistics.fmean(vals)
    std = statistics.pstdev(vals) if len(vals) > 1 else 0.0
    return {"mean": mean, "std": std, "n": len(vals)}


def percentile(values: Sequence[float], q: float) -> float:
    """Linear-interpolated percentile (q in [0, 100]); deterministic."""
    if not values:
        return 0.0
    arr = np.asarray(list(values), dtype=np.float64)
    return float(np.percentile(arr, q, method="linear"))


def latency_stats(latencies_ms: Sequence[float]) -> Dict[str, float]:
    vals = [float(x) for x in latencies_ms]
    if not vals:
        return {"n": 0, "p50_ms": 0.0, "p95_ms": 0.0, "p99_ms": 0.0, "mean_ms": 0.0}
    return {
        "n": len(vals),
        "p50_ms": percentile(vals, 50),
        "p95_ms": percentile(vals, 95),
        "p99_ms": percentile(vals, 99),
        "mean_ms": statistics.fmean(vals),
    }


def bootstrap_ci(
    stat_fn: Callable[[np.ndarray], float],
    n_items: int,
    n_boot: int = 1000,
    alpha: float = 0.05,
    seed: int = 20261115,
) -> Dict[str, float]:
    """Percentile bootstrap CI over item indices 0..n_items-1.

    ``stat_fn`` receives the resampled index array and returns a scalar.
    """
    if n_items <= 0:
        return {"estimate": 0.0, "lo": 0.0, "hi": 0.0, "n_boot": n_boot}
    rng = np.random.default_rng(seed)
    full = np.arange(n_items)
    estimate = float(stat_fn(full))
    samples = np.empty(n_boot, dtype=np.float64)
    for b in range(n_boot):
        idx = rng.integers(0, n_items, size=n_items)
        samples[b] = stat_fn(idx)
    lo = float(np.percentile(samples, 100 * alpha / 2))
    hi = float(np.percentile(samples, 100 * (1 - alpha / 2)))
    return {"estimate": estimate, "lo": lo, "hi": hi, "n_boot": n_boot}


def paired_bootstrap_pvalue(
    stat_a: Callable[[np.ndarray], float],
    stat_b: Callable[[np.ndarray], float],
    n_items: int,
    n_boot: int = 1000,
    seed: int = 20261115,
) -> Dict[str, float]:
    """Paired bootstrap test for delta = stat_a - stat_b on paired items.

    p-value uses the two-sided bootstrap sign test:
    ``2 * min(P(delta* <= 0), P(delta* >= 0))`` capped at 1.0.
    """
    rng = np.random.default_rng(seed)
    full = np.arange(n_items)
    delta = float(stat_a(full) - stat_b(full))
    diffs = np.empty(n_boot, dtype=np.float64)
    for b in range(n_boot):
        idx = rng.integers(0, n_items, size=n_items)
        diffs[b] = stat_a(idx) - stat_b(idx)
    p_le = float(np.mean(diffs <= 0))
    p_ge = float(np.mean(diffs >= 0))
    p_value = min(1.0, 2.0 * min(p_le, p_ge))
    lo = float(np.percentile(diffs, 2.5))
    hi = float(np.percentile(diffs, 97.5))
    return {
        "delta": delta,
        "ci95_lo": lo,
        "ci95_hi": hi,
        "p_value": p_value,
        "n_boot": n_boot,
    }


# ---------------------------------------------------------------------------
# Deterministic hashing-based text embeddings (CPU fallback / smoke backend)
# ---------------------------------------------------------------------------

EMBED_FALLBACK_NAME = "hash_char_ngram_fallback_v1"


def _char_ngrams(text: str, ns: Tuple[int, ...] = (1, 2, 3)) -> List[str]:
    """Lowercase text -> character n-grams (CJK friendly, no tokenizer needed)."""
    norm = "".join(str(text).lower().split())
    grams: List[str] = []
    for n in ns:
        if len(norm) >= n:
            for i in range(len(norm) - n + 1):
                grams.append(norm[i : i + n])
    return grams


def hash_embed_one(text: str, dim: int = 512) -> np.ndarray:
    """Deterministic signed hashing bag-of-char-ngrams embedding (L2 normalised).

    Uses blake2b so the values do not depend on PYTHONHASHSEED.
    """
    vec = np.zeros(dim, dtype=np.float32)
    grams = _char_ngrams(text)
    if not grams:
        return vec
    for g in grams:
        digest = hashlib.blake2b(g.encode("utf-8"), digest_size=8).digest()
        h = int.from_bytes(digest[:4], "little")
        sign = 1.0 if (digest[4] & 1) == 0 else -1.0
        vec[h % dim] += sign
    norm = float(np.linalg.norm(vec))
    if norm > 0:
        vec /= norm
    return vec


def hash_embeddings(texts: Sequence[str], dim: int = 512) -> np.ndarray:
    if not texts:
        return np.zeros((0, dim), dtype=np.float32)
    return np.stack([hash_embed_one(t, dim=dim) for t in texts], axis=0)


def l2_normalize(mat: np.ndarray) -> np.ndarray:
    mat = np.asarray(mat, dtype=np.float32)
    if mat.ndim == 1:
        norm = float(np.linalg.norm(mat))
        return mat / norm if norm > 0 else mat
    norms = np.linalg.norm(mat, axis=1, keepdims=True)
    norms = np.where(norms > 0, norms, 1.0)
    return mat / norms


# ---------------------------------------------------------------------------
# Misc
# ---------------------------------------------------------------------------


class Timer:
    """Context manager returning elapsed seconds via ``.elapsed_s``."""

    def __init__(self) -> None:
        self.elapsed_s = 0.0
        self._t0 = 0.0

    def __enter__(self) -> "Timer":
        self._t0 = time.perf_counter()
        return self

    def __exit__(self, *exc: Any) -> None:
        self.elapsed_s = time.perf_counter() - self._t0


def dir_size_bytes(path: Path) -> int:
    path = Path(path)
    if path.is_file():
        return path.stat().st_size
    total = 0
    for p in sorted(path.rglob("*")):
        if p.is_file():
            total += p.stat().st_size
    return total


def md_table(headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> str:
    out = ["| " + " | ".join(str(h) for h in headers) + " |",
           "| " + " | ".join("---" for _ in headers) + " |"]
    for row in rows:
        out.append("| " + " | ".join(str(c) for c in row) + " |")
    return "\n".join(out) + "\n"


def fmt_ci(stat: Dict[str, float], digits: int = 4) -> str:
    fmt = f"{{:.{digits}f}}"
    return f"{fmt.format(stat['estimate'])} [{fmt.format(stat['lo'])}, {fmt.format(stat['hi'])}]"
def configure_torch_threads(default: int = 4) -> int:
    """Limit PyTorch CPU intra-op threads (high core-count hosts otherwise spin
    hundreds of threads on small batches and become much slower)."""
    import os

    n = max(1, int(os.environ.get("TORCH_NUM_THREADS", str(default)) or default))
    try:
        import torch  # type: ignore

        torch.set_num_threads(n)
    except Exception:
        pass
    return n
