"""可选向量索引适配层（实验/演进接口，默认不接入现有召回路径）。

设计目标：
- 默认零额外依赖：仅使用项目已固定的 NumPy 实现精确内积检索（向量做 L2 归一化后
  内积等价于余弦相似度）；
- 环境安装 ``faiss``（如 ``faiss-cpu``）时可通过 ``backend="faiss_flat_ip"`` /
  ``"faiss_hnsw"`` 选择 FAISS 精确或近似索引；``backend="auto"`` 在 faiss 可用时
  选择 ``faiss_flat_ip``，否则回退 ``numpy``；
- 显式请求 faiss 后端但环境未安装时，默认 ``allow_fallback=True`` 优雅回退 numpy，
  设为 ``False`` 则抛出 ``VectorIndexUnavailableError``；
- 本模块不被 ``recall_service`` 等现有业务模块导入，不改变当前线上召回行为；
- 只依赖 NumPy，避免与 ``app.core.config`` / 数据库替身耦合，便于独立单测。

示例::

    index = create_vector_index(dim=512)
    index.add(["candidate:1", "candidate:2"], [[0.1, ...], [0.2, ...]])
    results = index.search(query_vector, k=10)  # [(id, cosine_score), ...]
"""
from __future__ import annotations

from typing import Iterable, Sequence

import numpy as np

__all__ = [
    "VectorIndexUnavailableError",
    "VectorIndex",
    "NumpyFlatIPIndex",
    "create_vector_index",
    "available_backends",
    "faiss_available",
    "resolve_backend",
]

SUPPORTED_BACKENDS = ("numpy", "faiss_flat_ip", "faiss_hnsw")


class VectorIndexUnavailableError(RuntimeError):
    """请求的向量索引后端在当前环境不可用（例如未安装 faiss）。"""


def _load_faiss():
    """延迟导入 faiss；未安装或导入失败返回 None，不影响 numpy 后端。"""
    try:  # pragma: no cover - 是否安装 faiss 取决于运行环境
        import faiss  # type: ignore

        return faiss
    except Exception:  # noqa: BLE001
        return None


def faiss_available() -> bool:
    return _load_faiss() is not None


def available_backends() -> tuple[str, ...]:
    """返回当前环境可用的索引后端名称（numpy 始终可用）。"""
    backends = ["numpy"]
    if faiss_available():
        backends.extend(["faiss_flat_ip", "faiss_hnsw"])
    return tuple(backends)


def resolve_backend(requested: str = "auto", *, allow_fallback: bool = True) -> str:
    """将请求的后端名解析为实际使用的后端。

    - ``auto``：faiss 可用时使用 ``faiss_flat_ip``，否则 ``numpy``；
    - 显式 faiss 后端但未安装：``allow_fallback=True`` 回退 ``numpy``，否则抛错；
    - 未知后端名一律 ``ValueError``。
    """
    name = (requested or "auto").strip().lower()
    if name not in (*SUPPORTED_BACKENDS, "auto"):
        raise ValueError(f"不支持的向量索引后端: {requested!r}")
    has_faiss = faiss_available()
    if name == "auto":
        return "faiss_flat_ip" if has_faiss else "numpy"
    if name.startswith("faiss_") and not has_faiss:
        if allow_fallback:
            return "numpy"
        raise VectorIndexUnavailableError("当前环境未安装 faiss，无法使用请求的索引后端")
    return name


def _normalize_rows(matrix: np.ndarray) -> np.ndarray:
    """按行做 L2 归一化；全零向量保持为零（不产生 NaN）。"""
    arr = np.ascontiguousarray(matrix, dtype=np.float32)
    if arr.ndim != 2:
        raise ValueError("vectors 必须为二维矩阵")
    norms = np.linalg.norm(arr, axis=1, keepdims=True)
    safe = np.where(norms > 0, norms, np.float32(1.0))
    return (arr / safe).astype(np.float32, copy=False)


class VectorIndex:
    """向量索引公共接口：归一化内积（余弦相似度）Top-K 检索。"""

    backend: str = "base"

    def __init__(self, dim: int) -> None:
        if not isinstance(dim, (int, np.integer)) or int(dim) <= 0:
            raise ValueError("dim 必须为正整数")
        self.dim = int(dim)

    def __len__(self) -> int:  # pragma: no cover - 由子类实现
        raise NotImplementedError

    def add(self, ids: Sequence[object], vectors: Iterable) -> None:  # pragma: no cover
        raise NotImplementedError

    def search(self, query: Sequence[float], k: int = 10) -> list[tuple[object, float]]:  # pragma: no cover
        raise NotImplementedError

    def clear(self) -> None:  # pragma: no cover - 由子类实现
        raise NotImplementedError

    # ---- 公共校验辅助 ----
    def _validate_vectors(self, vectors: Iterable, expected_rows: int | None = None) -> np.ndarray:
        matrix = np.asarray(list(vectors) if not isinstance(vectors, np.ndarray) else vectors,
                            dtype=np.float32)
        if matrix.size == 0:
            if expected_rows in (None, 0):
                return np.zeros((0, self.dim), dtype=np.float32)
            raise ValueError("向量数量与 ids 数量不一致")
        if matrix.ndim == 1:
            matrix = matrix.reshape(1, -1)
        if matrix.ndim != 2 or matrix.shape[1] != self.dim:
            raise ValueError(f"向量维度必须为 {self.dim}")
        if expected_rows is not None and matrix.shape[0] != expected_rows:
            raise ValueError("向量数量与 ids 数量不一致")
        return _normalize_rows(matrix)

    def _validate_query(self, query: Sequence[float]) -> np.ndarray:
        arr = np.asarray(query, dtype=np.float32).reshape(-1)
        if arr.shape[0] != self.dim:
            raise ValueError(f"查询向量维度必须为 {self.dim}")
        matrix = _normalize_rows(arr.reshape(1, -1))
        return matrix[0]


class NumpyFlatIPIndex(VectorIndex):
    """纯 NumPy 精确内积索引（默认后端，零额外依赖）。"""

    backend = "numpy"

    def __init__(self, dim: int) -> None:
        super().__init__(dim)
        self._ids: list[object] = []
        self._matrix = np.zeros((0, self.dim), dtype=np.float32)

    def __len__(self) -> int:
        return len(self._ids)

    def add(self, ids: Sequence[object], vectors: Iterable) -> None:
        id_list = list(ids)
        matrix = self._validate_vectors(vectors, expected_rows=len(id_list))
        if not id_list:
            return
        existing = set(self._ids)
        if len(set(map(_hashable, id_list))) != len(id_list):
            raise ValueError("ids 中存在重复项")
        if any(_hashable(item) in existing for item in id_list):
            raise ValueError("ids 与已索引项重复")
        self._ids.extend(id_list)
        self._matrix = np.vstack([self._matrix, matrix]).astype(np.float32, copy=False)

    def search(self, query: Sequence[float], k: int = 10) -> list[tuple[object, float]]:
        q = self._validate_query(query)
        if not self._ids:
            return []
        limit = min(int(k), len(self._ids))
        if limit <= 0:
            return []
        scores = self._matrix @ q
        # 稳定排序：同分时按插入顺序返回，保证结果可复现。
        order = np.argsort(-scores, kind="stable")[:limit]
        return [(self._ids[int(i)], float(scores[int(i)])) for i in order]

    def clear(self) -> None:
        self._ids.clear()
        self._matrix = np.zeros((0, self.dim), dtype=np.float32)


class _FaissIndex(VectorIndex):
    """FAISS 精确（FlatIP）或 HNSW 近似索引封装；仅在安装 faiss 时可用。"""

    def __init__(self, dim: int, *, kind: str, hnsw_m: int = 32) -> None:
        super().__init__(dim)
        faiss_module = _load_faiss()
        if faiss_module is None:
            raise VectorIndexUnavailableError("当前环境未安装 faiss")
        self._faiss = faiss_module
        if kind == "flat":
            self.backend = "faiss_flat_ip"
            self._index = faiss_module.IndexFlatIP(self.dim)
        else:
            self.backend = "faiss_hnsw"
            self._index = faiss_module.IndexHNSWFlat(self.dim, int(hnsw_m))
            if hasattr(self._index, "hnsw"):
                self._index.hnsw.efSearch = 64
        self._ids: list[object] = []

    def __len__(self) -> int:
        return len(self._ids)

    def add(self, ids: Sequence[object], vectors: Iterable) -> None:
        id_list = list(ids)
        matrix = self._validate_vectors(vectors, expected_rows=len(id_list))
        if not id_list:
            return
        existing = set(self._ids)
        if len(set(map(_hashable, id_list))) != len(id_list):
            raise ValueError("ids 中存在重复项")
        if any(_hashable(item) in existing for item in id_list):
            raise ValueError("ids 与已索引项重复")
        self._index.add(matrix)
        self._ids.extend(id_list)

    def search(self, query: Sequence[float], k: int = 10) -> list[tuple[object, float]]:
        q = self._validate_query(query)
        if not self._ids:
            return []
        limit = min(int(k), len(self._ids))
        if limit <= 0:
            return []
        scores, indices = self._index.search(q.reshape(1, -1), limit)
        results: list[tuple[object, float]] = []
        for score, idx in zip(scores[0], indices[0]):
            if idx < 0 or idx >= len(self._ids):
                continue
            results.append((self._ids[int(idx)], float(score)))
        return results

    def clear(self) -> None:
        self._ids.clear()
        self._index.reset()


def _hashable(value: object) -> object:
    try:
        hash(value)
    except TypeError:
        return ("__unhashable__", repr(value))
    return value


def create_vector_index(
    dim: int,
    backend: str = "auto",
    *,
    allow_fallback: bool = True,
    hnsw_m: int = 32,
) -> VectorIndex:
    """创建向量索引实例（默认 numpy；不修改任何现有召回逻辑）。"""
    resolved = resolve_backend(backend, allow_fallback=allow_fallback)
    if resolved == "numpy":
        return NumpyFlatIPIndex(dim)
    if resolved == "faiss_flat_ip":
        return _FaissIndex(dim, kind="flat")
    if resolved == "faiss_hnsw":
        return _FaissIndex(dim, kind="hnsw", hnsw_m=hnsw_m)
    raise ValueError(f"不支持的向量索引后端: {backend!r}")  # pragma: no cover
