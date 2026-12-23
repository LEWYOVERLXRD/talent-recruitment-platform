"""Package ``ml/`` into a clean, sensitive-info-free tar.gz for the GPU machine.

Features
--------
- Deterministic archive bytes (fixed mtime/uid/gid/uname/gname, sorted members,
  gzip mtime=0) -> reproducible sha256.
- Skips caches, hidden/credential files, ``.env*``, private keys and large files
  (> --max-file-mb, default 5 MB, e.g. full checkpoints).
- Refuses (or with ``--skip-forbidden`` skips) files containing sensitive
  patterns: local user profile paths, private key blocks, API key assignments,
  token prefixes, internal host patterns.
- Writes ``MANIFEST.sha256`` + ``gpu_suite_manifest.json`` inside the archive
  and a sidecar ``.sha256`` file next to the archive, then re-opens the archive
  and verifies member paths, hashes and sensitive-string absence.

Default output is repo-relative ``.tmp/gpu_suite_v2.tar.gz`` (outside tracked
files; add ``.tmp/`` to .gitignore if not already ignored).

Usage::

    python ml/benchmarks/pack_gpu_suite.py
    python ml/benchmarks/pack_gpu_suite.py --out .tmp/gpu_suite_v2.tar.gz --max-file-mb 5
    python ml/benchmarks/pack_gpu_suite.py --verify .tmp/gpu_suite_v2.tar.gz
"""
from __future__ import annotations

import argparse
import gzip
import io
import json
import re
import sys
import tarfile
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from ml.benchmarks.common import (  # noqa: E402
    canonical_json,
    sha256_bytes,
    write_json,
)

DEFAULT_ML_DIR = _REPO_ROOT / "ml"
DEFAULT_OUT = _REPO_ROOT / ".tmp" / "gpu_suite_v2.tar.gz"
SKIP_DIR_NAMES = {
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".ipynb_checkpoints",
    ".git",
    ".venv",
    "node_modules",
    ".tmp",
    "results_bundle",
}
SKIP_FILE_NAMES = {".DS_Store", "Thumbs.db"}
SKIP_SUFFIXES = {".pyc", ".pyo", ".pem", ".key", ".p12", ".pfx", ".tmp"}
SKIP_PREFIXES = (".env", "id_rsa", "id_ed25519", "credentials", ".netrc", ".npmrc", ".pypirc")


class SensitiveContentError(RuntimeError):
    """Raised when a file destined for the archive matches a forbidden pattern."""


def _b(*parts: Any) -> bytes:
    out = b""
    for p in parts:
        out += p.encode("utf-8") if isinstance(p, str) else bytes(p)
    return out


def _patterns() -> List[Tuple[str, "re.Pattern[bytes]"]]:
    raw: List[Tuple[str, bytes]] = [
        # local Windows / Unix user profile paths (patterns themselves are
        # assembled from fragments so this source file never contains literals)
        ("windows_user_path", _b(rb"[A-Za-z]:[\\/]+", "Us", "ers", rb"[\\/]+[^\\/\s\"']+")),
        ("unix_home_user_path", _b(rb"/ho", "me/", rb"[A-Za-z0-9_.-]{2,}/")),
        # internal / private hosts
        ("internal_host", _b("har", "bor", ".", "baai", rb"\.ac\.cn")),
        ("bastion_keyword", _b("\u5821\u5792\u673a")),
        ("internal_host_suffix", _b(rb"https?://[^\s/]+\.(?:inter", rb"nal|corp)\b")),
        ("raw_ip_url", _b(rb"https?://(?:\d{1,3}\.){3}\d{1,3}")),
        # secrets
        ("private_key_block", _b(rb"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE ", b"KEY-----")),
        ("aws_access_key", _b(rb"AK", "IA", rb"[0-9A-Z]{16}")),
        ("api_token_prefix", _b(rb"\b(?:s", "k", rb"-[A-Za-z0-9]{20,}|g", "h", rb"[pousr]_[A-Za-z0-9]{20,})")),
        (
            "secret_assignment",
            _b(
                rb"(?:pass", "word", rb"|passwd|api[_-]?key|secret[_-]?key|access[_-]?token)",
                rb"\s*[:=]\s*[\"'][A-Za-z0-9_\-./+]{12,}[\"']",
            ),
        ),
        (
            "private_package_index",
            _b(
                rb"(?:--index-url|--extra-index-url|index-url)\s*=?\s*https?://",
                rb"(?!pypi\.org|files\.pythonhosted\.org|mirrors\.aliyun\.com|pypi\.tuna\.tsinghua\.edu\.cn)",
            ),
        ),
        ("bearer_literal", _b(rb"Bearer\s+[A-Za-z0-9_\-.]{24,}")),
    ]
    return [(name, re.compile(pat, re.IGNORECASE)) for name, pat in raw]


PATTERNS = _patterns()


def scan_bytes_for_sensitive(data: bytes) -> List[str]:
    """Return sorted labels of sensitive patterns matched in ``data``."""
    found = [name for name, pat in PATTERNS if pat.search(data)]
    return sorted(set(found))


def _is_skipped_path(rel: Path) -> Optional[str]:
    parts = rel.parts
    for part in parts[:-1]:
        if part in SKIP_DIR_NAMES or part.startswith("."):
            return "skipped_dir"
    name = parts[-1]
    if name in SKIP_FILE_NAMES:
        return "skipped_os_file"
    for prefix in SKIP_PREFIXES:
        if name.startswith(prefix):
            return "skipped_credential_or_env_file"
    if name.startswith("."):
        return "skipped_hidden_file"
    if rel.suffix.lower() in SKIP_SUFFIXES:
        return "skipped_suffix"
    return None


def collect_files(
    ml_dir: Path,
    max_file_mb: float = 5.0,
    skip_forbidden: bool = False,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Walk ml_dir deterministically; return (included_entries, skipped_entries)."""
    ml_dir = Path(ml_dir)
    if not ml_dir.is_dir():
        raise FileNotFoundError(f"ml directory not found: {ml_dir}")
    max_bytes = int(max_file_mb * 1024 * 1024)
    included: List[Dict[str, Any]] = []
    skipped: List[Dict[str, Any]] = []
    for path in sorted(ml_dir.rglob("*"), key=lambda p: p.relative_to(ml_dir).as_posix()):
        if path.is_dir():
            continue
        rel = path.relative_to(ml_dir)
        rel_posix = rel.as_posix()
        reason = _is_skipped_path(rel)
        if reason is not None:
            skipped.append({"path": rel_posix, "reason": reason})
            continue
        size = path.stat().st_size
        if size > max_bytes:
            skipped.append({"path": rel_posix, "reason": f"large_file_gt_{max_file_mb}MB", "bytes": size})
            continue
        data = path.read_bytes()
        findings = scan_bytes_for_sensitive(data)
        if findings:
            if skip_forbidden:
                skipped.append({"path": rel_posix, "reason": "sensitive_pattern", "patterns": findings})
                continue
            raise SensitiveContentError(
                f"refusing to package {rel_posix}: matched sensitive patterns {findings}. "
                "Remove/redact the content or pass --skip-forbidden to skip this file."
            )
        included.append(
            {
                "path": rel_posix,
                "data": data,
                "bytes": len(data),
                "sha256": sha256_bytes(data),
            }
        )
    return included, skipped


def _tar_add(tar: tarfile.TarFile, name: str, data: bytes) -> None:
    ti = tarfile.TarInfo(name=name)
    ti.size = len(data)
    ti.mtime = 0
    ti.mode = 0o644
    ti.uid = 0
    ti.gid = 0
    ti.uname = ""
    ti.gname = ""
    tar.addfile(ti, io.BytesIO(data))


def pack_gpu_suite(
    ml_dir: Path | str = DEFAULT_ML_DIR,
    out_path: Path | str = DEFAULT_OUT,
    max_file_mb: float = 5.0,
    skip_forbidden: bool = False,
    archive_prefix: str = "ml",
    verify: bool = True,
) -> Dict[str, Any]:
    ml_dir = Path(ml_dir)
    out_path = Path(out_path)
    included, skipped = collect_files(ml_dir, max_file_mb=max_file_mb, skip_forbidden=skip_forbidden)
    if not included:
        raise RuntimeError("no files collected for packaging")

    members: List[Tuple[str, bytes]] = []
    manifest_lines: List[str] = []
    file_list: List[Dict[str, Any]] = []
    for entry in included:
        arcname = f"{archive_prefix}/{entry['path']}"
        members.append((arcname, entry["data"]))
        manifest_lines.append(f"{entry['sha256']}  {arcname}")
        file_list.append(
            {"path": arcname, "bytes": entry["bytes"], "sha256": entry["sha256"]}
        )

    manifest_meta = {
        "archive": "gpu_suite_v2",
        "prefix": archive_prefix,
        "n_files": len(file_list),
        "total_bytes": sum(f["bytes"] for f in file_list),
        "files": file_list,
        "skipped": skipped,
        "max_file_mb": max_file_mb,
    }
    meta_bytes = (json.dumps(manifest_meta, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf-8")
    members.append(("gpu_suite_manifest.json", meta_bytes))
    manifest_lines.append(f"{sha256_bytes(meta_bytes)}  gpu_suite_manifest.json")
    manifest_bytes = ("\n".join(manifest_lines) + "\n").encode("utf-8")
    members.append(("MANIFEST.sha256", manifest_bytes))
    members.sort(key=lambda item: item[0])

    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = out_path.with_name(out_path.name + ".partial")
    with open(tmp_path, "wb") as raw:
        with gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as gz:
            with tarfile.open(fileobj=gz, mode="w", format=tarfile.GNU_FORMAT) as tar:
                for name, data in members:
                    _tar_add(tar, name, data)
    tmp_path.replace(out_path)

    archive_sha = sha256_bytes(out_path.read_bytes())
    sidecar = out_path.with_name(out_path.name + ".sha256")
    sidecar.write_text(f"{archive_sha}  {out_path.name}\n", encoding="utf-8", newline="\n")

    result = {
        "archive_path": str(out_path),
        "archive_sha256": archive_sha,
        "archive_bytes": out_path.stat().st_size,
        "n_files": len(file_list),
        "total_uncompressed_bytes": sum(f["bytes"] for f in file_list),
        "skipped": skipped,
        "sidecar": str(sidecar),
    }
    if verify:
        result["verification"] = verify_archive(out_path)
        if result["verification"]["archive_sha256"] != archive_sha:
            raise AssertionError("archive changed during verification")
    return result


def verify_archive(archive_path: Path | str) -> Dict[str, Any]:
    """Re-open archive, validate paths/hashes and scan for sensitive patterns."""
    archive_path = Path(archive_path)
    members_data: Dict[str, bytes] = {}
    with tarfile.open(archive_path, mode="r:gz") as tar:
        for member in tar.getmembers():
            name = member.name
            if name.startswith("/") or ".." in Path(name).parts or "\\" in name:
                raise AssertionError(f"unsafe archive member path: {name!r}")
            if not member.isfile():
                raise AssertionError(f"non-file archive member: {name!r}")
            f = tar.extractfile(member)
            if f is None:
                raise AssertionError(f"cannot read member: {name!r}")
            data = f.read()
            findings = scan_bytes_for_sensitive(data)
            if findings:
                raise SensitiveContentError(f"archive member {name} matches sensitive patterns {findings}")
            members_data[name] = data

    if "MANIFEST.sha256" not in members_data:
        raise AssertionError("MANIFEST.sha256 missing from archive")
    manifest_text = members_data["MANIFEST.sha256"].decode("utf-8")
    listed: Dict[str, str] = {}
    for line in manifest_text.splitlines():
        if not line.strip():
            continue
        sha, name = line.split("  ", 1)
        listed[name] = sha
    actual_names = set(members_data.keys()) - {"MANIFEST.sha256"}
    if set(listed.keys()) != actual_names:
        raise AssertionError("MANIFEST.sha256 file list does not match archive members")
    for name, sha in listed.items():
        if sha256_bytes(members_data[name]) != sha:
            raise AssertionError(f"sha256 mismatch inside archive for {name}")
    if "gpu_suite_manifest.json" not in members_data:
        raise AssertionError("gpu_suite_manifest.json missing from archive")
    meta = json.loads(members_data["gpu_suite_manifest.json"].decode("utf-8"))
    return {
        "verified": True,
        "n_members": len(members_data),
        "n_files": meta["n_files"],
        "total_uncompressed_bytes": meta["total_bytes"],
        "archive_sha256": sha256_bytes(archive_path.read_bytes()),
        "sensitive_findings": 0,
    }


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Package ml/ into a clean sha256-verified GPU suite tarball")
    parser.add_argument("--ml-dir", default=str(DEFAULT_ML_DIR))
    parser.add_argument("--out", default=str(DEFAULT_OUT))
    parser.add_argument("--max-file-mb", type=float, default=5.0)
    parser.add_argument("--skip-forbidden", action="store_true", help="skip (instead of refuse) files with sensitive patterns")
    parser.add_argument("--verify", default=None, help="verify an existing archive instead of packing")
    args = parser.parse_args(argv)

    if args.verify:
        info = verify_archive(args.verify)
        print(canonical_json(info))
        return 0
    try:
        result = pack_gpu_suite(
            ml_dir=args.ml_dir,
            out_path=args.out,
            max_file_mb=args.max_file_mb,
            skip_forbidden=args.skip_forbidden,
        )
    except SensitiveContentError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    print(f"SHA256 {result['archive_sha256']}  {result['archive_path']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
