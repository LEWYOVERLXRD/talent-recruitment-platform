"""可选向量索引适配层单测：numpy 精确内积、faiss 缺失降级与输入校验。"""
import numpy as np
import pytest

from app.services import vector_index
from app.services.vector_index import (
    NumpyFlatIPIndex,
    VectorIndexUnavailableError,
    available_backends,
    create_vector_index,
    resolve_backend,
)


def test_available_backends_always_contains_numpy():
    backends = available_backends()
    assert backends[0] == "numpy"
    if vector_index.faiss_available():
        assert "faiss_flat_ip" in backends and "faiss_hnsw" in backends
    else:
        assert backends == ("numpy",)


def test_default_backend_is_numpy_and_index_works():
    index = create_vector_index(dim=3, backend="numpy")
    assert isinstance(index, NumpyFlatIPIndex)
    assert index.backend == "numpy"
    index.add(["a", "b"], [[1.0, 0.0, 0.0], [0.0, 2.0, 0.0]])
    results = index.search([0.9, 0.1, 0.0], k=2)
    assert [item[0] for item in results] == ["a", "b"]
    assert results[0][1] == pytest.approx(0.9 / np.sqrt(0.82), abs=1e-6)
    assert results[1][1] == pytest.approx(0.1 / np.sqrt(0.82), abs=1e-6)


def test_search_scores_bounded_and_zero_vector_scores_zero():
    index = create_vector_index(dim=2, backend="numpy")
    index.add(["zero", "unit"], [[0.0, 0.0], [1.0, 0.0]])
    results = index.search([1.0, 0.0], k=2)
    assert results[0][0] == "unit"
    assert results[0][1] == pytest.approx(1.0)
    assert results[1] == ("zero", pytest.approx(0.0))


def test_empty_index_and_k_edge_cases():
    index = create_vector_index(dim=2, backend="numpy")
    assert len(index) == 0
    assert index.search([1.0, 0.0], k=5) == []
    index.add([1, 2], [[1.0, 0.0], [0.0, 1.0]])
    assert len(index) == 2
    assert index.search([1.0, 0.0], k=0) == []
    assert index.search([1.0, 0.0], k=-1) == []
    assert len(index.search([1.0, 0.0], k=99)) == 2


def test_duplicate_ids_rejected_without_mutating_index():
    index = create_vector_index(dim=2, backend="numpy")
    index.add(["a"], [[1.0, 0.0]])
    with pytest.raises(ValueError):
        index.add(["a"], [[0.0, 1.0]])
    with pytest.raises(ValueError):
        index.add(["b", "b"], [[0.0, 1.0], [0.0, 1.0]])
    assert len(index) == 1


def test_dimension_and_row_count_validation():
    index = create_vector_index(dim=3, backend="numpy")
    with pytest.raises(ValueError):
        create_vector_index(dim=0)
    with pytest.raises(ValueError):
        index.add(["a"], [[1.0, 2.0]])
    with pytest.raises(ValueError):
        index.add(["a", "b"], [[1.0, 2.0, 3.0]])
    with pytest.raises(ValueError):
        index.search([1.0, 2.0])
    with pytest.raises(ValueError):
        index.add([], [[1.0, 2.0, 3.0]])


def test_empty_add_and_clear():
    index = create_vector_index(dim=2, backend="numpy")
    index.add([], [])
    assert len(index) == 0
    index.add(["a"], [[1.0, 0.0]])
    index.clear()
    assert len(index) == 0
    assert index.search([1.0, 0.0]) == []


def test_tie_break_is_deterministic_by_insertion_order():
    index = create_vector_index(dim=2, backend="numpy")
    index.add([3, 1, 2], [[1.0, 0.0], [1.0, 0.0], [1.0, 0.0]])
    results = index.search([1.0, 0.0], k=3)
    assert [item[0] for item in results] == [3, 1, 2]


def test_unknown_backend_raises_value_error():
    with pytest.raises(ValueError):
        resolve_backend("milvus")
    with pytest.raises(ValueError):
        create_vector_index(dim=2, backend="unknown")


def test_faiss_missing_falls_back_to_numpy(monkeypatch):
    monkeypatch.setattr(vector_index, "_load_faiss", lambda: None)
    assert resolve_backend("auto") == "numpy"
    assert resolve_backend("faiss_flat_ip") == "numpy"
    assert resolve_backend("faiss_hnsw", allow_fallback=True) == "numpy"
    index = create_vector_index(dim=2, backend="faiss_hnsw")
    assert isinstance(index, NumpyFlatIPIndex)
    with pytest.raises(VectorIndexUnavailableError):
        resolve_backend("faiss_flat_ip", allow_fallback=False)
    with pytest.raises(VectorIndexUnavailableError):
        create_vector_index(dim=2, backend="faiss_hnsw", allow_fallback=False)


def test_auto_selects_faiss_when_available(monkeypatch):
    class _FakeFaiss:
        pass

    monkeypatch.setattr(vector_index, "_load_faiss", lambda: _FakeFaiss())
    assert resolve_backend("auto") == "faiss_flat_ip"
    assert resolve_backend("numpy") == "numpy"
    assert set(available_backends()) == {"numpy", "faiss_flat_ip", "faiss_hnsw"}


@pytest.mark.skipif(not vector_index.faiss_available(), reason="faiss 未安装")
def test_faiss_backends_agree_with_numpy_top1():  # pragma: no cover - 依赖可选 faiss
    rng = np.random.default_rng(42)
    vectors = rng.normal(size=(32, 8)).astype("float32")
    ids = [f"v{i}" for i in range(32)]
    query = rng.normal(size=8).astype("float32")
    numpy_index = create_vector_index(dim=8, backend="numpy")
    numpy_index.add(ids, vectors)
    expected = numpy_index.search(query, k=5)
    for backend in ("faiss_flat_ip", "faiss_hnsw"):
        index = create_vector_index(dim=8, backend=backend, allow_fallback=False)
        index.add(ids, vectors)
        results = index.search(query, k=5)
        assert len(results) == 5
        assert results[0][0] == expected[0][0]
