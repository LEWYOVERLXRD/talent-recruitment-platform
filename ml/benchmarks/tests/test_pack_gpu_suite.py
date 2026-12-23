"""Tests for pack_gpu_suite.py: determinism, sensitive-content refusal/skip,
large-file and credential-file filtering, archive verification and a sweep of
the repository's ml/benchmarks tree for forbidden literals."""
from __future__ import annotations

import gzip
import io
import json
import re
import tarfile
from pathlib import Path

import pytest

from ml.benchmarks import pack_gpu_suite as packer
from ml.benchmarks.common import sha256_file, sha256_text

REPO_ROOT = Path(__file__).resolve().parents[3]
BENCH_ROOT = REPO_ROOT / "ml" / "benchmarks"
ML_DIR = REPO_ROOT / "ml"


def _needles():
    """Assemble forbidden literals at runtime so this file stays clean."""
    win_user = "C:" + "\\" + "Us" + "ers" + "\\"
    internal_host = "har" + "bor" + "." + "baai"
    bastion = "\u5821\u5792\u673a"
    return [win_user, internal_host, bastion]


def _user_id_pattern():
    # Numeric local user id: match only as a standalone token, not as digits
    # embedded inside a JSON floating-point value.
    return re.compile(r"(?<!\d)21" + "649" + r"(?!\d)")


def test_pack_current_ml_is_deterministic_and_verified(tmp_path):
    out1 = tmp_path / "a" / "gpu_suite_v2.tar.gz"
    out2 = tmp_path / "b" / "gpu_suite_v2.tar.gz"
    r1 = packer.pack_gpu_suite(ML_DIR, out1, max_file_mb=5.0)
    r2 = packer.pack_gpu_suite(ML_DIR, out2, max_file_mb=5.0)
    assert r1["archive_sha256"] == r2["archive_sha256"]
    assert r1["n_files"] > 20
    assert r1["verification"]["verified"] is True
    assert r1["verification"]["sensitive_findings"] == 0
    assert out1.stat().st_size == r1["archive_bytes"]
    # sidecar sha256 matches
    sidecar = Path(r1["sidecar"])
    assert sidecar.exists()
    sidecar_text = sidecar.read_text(encoding="utf-8").strip()
    assert sidecar_text.split()[0] == r1["archive_sha256"]
    assert sidecar_text.endswith("gpu_suite_v2.tar.gz")

    # inspect archive contents
    with tarfile.open(out1, mode="r:gz") as tar:
        names = sorted(m.name for m in tar.getmembers())
    assert "MANIFEST.sha256" in names
    assert "gpu_suite_manifest.json" in names
    assert any(n.endswith("benchmarks/exp1_skill_ner/data/resume_skill_v2.jsonl") for n in names)
    assert any(n.endswith("benchmarks/exp4_bge_domain_ft/data/bge_train_triplets.jsonl") for n in names)
    assert not any("__pycache__" in n for n in names)
    assert not any(n.endswith(".pyc") for n in names)
    assert all(n.startswith("ml/") or n in ("MANIFEST.sha256", "gpu_suite_manifest.json") for n in names)
    skipped = r1["skipped"]
    assert any(s["reason"] == "skipped_dir" for s in skipped)
    meta = json.loads(
        tarfile.open(out1, mode="r:gz").extractfile("gpu_suite_manifest.json").read().decode("utf-8")
    )
    assert meta["n_files"] == r1["n_files"]
    assert meta["total_bytes"] == r1["total_uncompressed_bytes"]


def test_pack_refuses_sensitive_and_skips_when_allowed(tmp_path):
    ml = tmp_path / "ml"
    ml.mkdir()
    (ml / "ok.py").write_text("print('hello')\n", encoding="utf-8")
    # assemble a windows user path at runtime
    bad_text = "path = " + "C:" + "\\" + "Us" + "ers" + "\\" + "someone" + "\\data\n"
    (ml / "leak.py").write_text(bad_text, encoding="utf-8")
    with pytest.raises(packer.SensitiveContentError) as excinfo:
        packer.pack_gpu_suite(ml, tmp_path / "refuse.tar.gz")
    assert "leak.py" in str(excinfo.value)

    r = packer.pack_gpu_suite(ml, tmp_path / "skip.tar.gz", skip_forbidden=True)
    assert r["verification"]["verified"] is True
    skipped = {s["path"]: s for s in r["skipped"]}
    assert skipped["leak.py"]["reason"] == "sensitive_pattern"
    assert "windows_user_path" in skipped["leak.py"]["patterns"]
    with tarfile.open(tmp_path / "skip.tar.gz", mode="r:gz") as tar:
        names = [m.name for m in tar.getmembers()]
    assert "ml/ok.py" in names
    assert "ml/leak.py" not in names


def test_pack_filters_credentials_hidden_and_large_files(tmp_path):
    ml = tmp_path / "ml"
    (ml / "sub").mkdir(parents=True)
    (ml / "sub" / "keep.py").write_text("x = 1\n", encoding="utf-8")
    (ml / ".env").write_text("SOME=value\n", encoding="utf-8")
    (ml / ".env.local").write_text("SOME=value\n", encoding="utf-8")
    (ml / "id_rsa").write_text("not really a key\n", encoding="utf-8")
    (ml / "server.key").write_text("dummy\n", encoding="utf-8")
    (ml / ".hidden.py").write_text("x = 1\n", encoding="utf-8")
    (ml / "credentials.json").write_text("{}\n", encoding="utf-8")
    (ml / "__pycache__").mkdir()
    (ml / "__pycache__" / "x.pyc").write_bytes(b"\x00\x01")
    (ml / "big.bin").write_bytes(b"0" * 200_000)  # ~0.19 MB
    (ml / "notes.txt").write_text("clean notes\n", encoding="utf-8")

    r = packer.pack_gpu_suite(ml, tmp_path / "clean.tar.gz", max_file_mb=0.1)
    assert r["verification"]["verified"] is True
    with tarfile.open(tmp_path / "clean.tar.gz", mode="r:gz") as tar:
        names = sorted(m.name for m in tar.getmembers())
    file_members = [n for n in names if n.startswith("ml/")]
    assert file_members == ["ml/notes.txt", "ml/sub/keep.py"]
    reasons = {s["path"]: s["reason"] for s in r["skipped"]}
    assert reasons[".env"] == "skipped_credential_or_env_file"
    assert reasons[".env.local"] == "skipped_credential_or_env_file"
    assert reasons["id_rsa"] == "skipped_credential_or_env_file"
    assert reasons["server.key"] == "skipped_suffix"
    assert reasons[".hidden.py"] == "skipped_hidden_file"
    assert reasons["credentials.json"] == "skipped_credential_or_env_file"
    assert reasons["__pycache__/x.pyc"] == "skipped_dir"
    assert reasons["big.bin"].startswith("large_file_gt_")


def test_scan_bytes_detects_patterns_without_echoing_content():
    samples = {
        "windows_user_path": b"x = '" + ("C:" + "\\" + "Us" + "ers" + "\\").encode() + b"bob\\proj'",
        "internal_host": ("https://" + "har" + "bor" + "." + "baai" + ".ac.cn/x").encode(),
        "bastion_keyword": "\u5821\u5792\u673a".encode("utf-8"),
        "private_key_block": ("-----BEGIN RSA " + "PRIV" + "ATE KEY-----").encode(),
        "api_token_prefix": ("sk-" + "A" * 28).encode(),
        "secret_assignment": ("pass" + "word" + ' = "SuperSecretValue12345"').encode(),
    }
    for label, data in samples.items():
        found = packer.scan_bytes_for_sensitive(data)
        assert label in found, (label, found)
    assert packer.scan_bytes_for_sensitive(b"clean python code\nprint(1)\n") == []


def test_verify_archive_rejects_unsafe_paths_and_tampering(tmp_path):
    # unsafe member path
    bad_tar = tmp_path / "bad.tar.gz"
    with open(bad_tar, "wb") as raw:
        with gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as gz:
            with tarfile.open(fileobj=gz, mode="w") as tar:
                data = b"evil"
                ti = tarfile.TarInfo(name="../evil.txt")
                ti.size = len(data)
                tar.addfile(ti, io.BytesIO(data))
    with pytest.raises(AssertionError):
        packer.verify_archive(bad_tar)

    # tampered content with stale manifest hash
    tampered = tmp_path / "tampered.tar.gz"
    manifest = (sha256_text("good") + "  ml/a.py\n").encode()
    with open(tampered, "wb") as raw:
        with gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as gz:
            with tarfile.open(fileobj=gz, mode="w") as tar:
                for name, data in [
                    ("ml/a.py", b"tampered"),
                    ("MANIFEST.sha256", manifest),
                    ("gpu_suite_manifest.json", b'{"n_files":1,"total_bytes":8}'),
                ]:
                    ti = tarfile.TarInfo(name=name)
                    ti.size = len(data)
                    tar.addfile(ti, io.BytesIO(data))
    with pytest.raises(AssertionError):
        packer.verify_archive(tampered)

    # sensitive content inside archive member
    sensitive_tar = tmp_path / "sensitive.tar.gz"
    leak = ("C:" + "\\" + "Us" + "ers" + "\\").encode() + b"bob"
    with open(sensitive_tar, "wb") as raw:
        with gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as gz:
            with tarfile.open(fileobj=gz, mode="w") as tar:
                for name, data in [
                    ("ml/a.py", leak),
                    ("MANIFEST.sha256", (sha256_text(leak.decode()) + "  ml/a.py\n").encode()),
                    ("gpu_suite_manifest.json", b'{"n_files":1,"total_bytes":1}'),
                ]:
                    ti = tarfile.TarInfo(name=name)
                    ti.size = len(data)
                    tar.addfile(ti, io.BytesIO(data))
    with pytest.raises(packer.SensitiveContentError):
        packer.verify_archive(sensitive_tar)


def test_benchmarks_tree_contains_no_forbidden_literals():
    needles = _needles()
    user_id_re = _user_id_pattern()
    hits = []
    for path in sorted(BENCH_ROOT.rglob("*")):
        if not path.is_file():
            continue
        if "__pycache__" in path.parts or path.suffix in {".pyc", ".npz", ".gz"}:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            text = path.read_bytes().decode("latin-1")
        for needle in needles:
            if needle in text:
                hits.append((path.relative_to(REPO_ROOT).as_posix(), needle[:3] + "..."))
        if user_id_re.search(text):
            hits.append((path.relative_to(REPO_ROOT).as_posix(), "user_id"))
    assert hits == [], hits


def test_pack_cli_verify_mode(tmp_path):
    out = tmp_path / "gpu_suite_v2.tar.gz"
    rc = packer.main(["--ml-dir", str(ML_DIR), "--out", str(out)])
    assert rc == 0
    assert out.exists()
    rc2 = packer.main(["--verify", str(out)])
    assert rc2 == 0
