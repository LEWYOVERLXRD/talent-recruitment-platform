# -*- coding: utf-8 -*-
"""训练实现组共享工具：样本加载、切句（PROTOCOL §4 冻结）、BIO 互转、
smoke 用字符级 tokenizer、证据句提取、随机种子。

仅依赖标准库 + torch（惰性）。不依赖仓库内其他模块。
"""
from __future__ import annotations

import json
import random
import re
import unicodedata
from pathlib import Path
from typing import Iterable

# ---------------------------------------------------------------- 常量（冻结口径）

BIO_TAGS = ["O", "B", "I"]
CONTEXT_LABELS = [
    "explicit_use",
    "explicit_negation",
    "future_plan",
    "other",
    "insufficient_evidence",
]
BIO2ID = {t: i for i, t in enumerate(BIO_TAGS)}
CTX2ID = {t: i for i, t in enumerate(CONTEXT_LABELS)}

# 特殊 token 的 offset 约定（与 HF fast tokenizer 一致）：空区间 (0, 0)
EMPTY_OFFSET = (0, 0)

SENT_SPLIT_RE = re.compile(r"[。！？；\n!?]+")


def normalize(s: str) -> str:
    """技能名归一化（PROTOCOL §9 冻结，与平台 skill_service.normalize 逐字一致）。"""
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", s)).casefold()


# ---------------------------------------------------------------- 句子切分（PROTOCOL §4 冻结）

def split_segments(text: str) -> list[str]:
    """evidence_sentence / 训练推理句子单元统一口径（英文句点不切）。"""
    return [s.strip() for s in SENT_SPLIT_RE.split(text) if s.strip()]


def segment_spans(text: str) -> list[tuple[int, int, str]]:
    """返回 [(start, end, segment)]：segment 是 text 的逐字子串（已 strip），区间按原文下标。"""
    out = []

    def _append(start: int, piece: str) -> None:
        seg = piece.strip()
        if not seg:
            return
        ls = 0
        while ls < len(piece) and piece[ls].isspace():
            ls += 1
        rs = len(piece) - 1
        while rs >= 0 and piece[rs].isspace():
            rs -= 1
        out.append((start + ls, start + rs + 1, piece[ls : rs + 1]))

    pos = 0
    for m in SENT_SPLIT_RE.finditer(text):
        _append(pos, text[pos : m.start()])
        pos = m.end()
    _append(pos, text[pos:])
    return out


def evidence_for_span(text: str, start: int, end: int) -> str:
    """包含提及 [start,end) 的最小完整原句（PROTOCOL §4 的 segment）。"""
    for s, e, seg in segment_spans(text):
        if s <= start and end <= e:
            return seg
    raise ValueError(
        f"span [{start},{end}) 未完整落入任何 segment（可能横跨切分符或越界）"
    )


# ---------------------------------------------------------------- 数据加载

def load_jsonl(path: str | Path) -> list[dict]:
    rows = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def load_json(path: str | Path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def load_split_ids(path: str | Path) -> list[str]:
    """读取 ml/data/splits/{train,dev,test}.json 的 id 列表（兼容裸数组或 {"ids": [...]}）。"""
    data = load_json(path)
    if isinstance(data, list):
        return [str(x) for x in data]
    if isinstance(data, dict) and isinstance(data.get("ids"), list):
        return [str(x) for x in data["ids"]]
    raise ValueError(f"无法从 {path} 解析 id 列表：顶层为 {type(data).__name__}")


def load_vocab(path: str | Path) -> dict:
    """加载 ml/data/skill_vocab.json（格式由数据组定义，这里宽松解析：{'skills': [...]} / 裸列表 / {'<name>': ...}）。"""
    data = load_json(path)
    if isinstance(data, list):
        return {"skills": data}
    if isinstance(data, dict):
        if isinstance(data.get("skills"), list):
            return data
        # 词表形如 {"技能名": {...}}：取键列表
        return {"skills": sorted(data.keys())}
    raise ValueError(f"无法解析词表 {path}")


def filter_by_ids(samples: Iterable[dict], ids: Iterable[str]) -> list[dict]:
    want = set(ids)
    return [s for s in samples if str(s.get("id")) in want]


def mentions_of(sample: dict) -> list[dict]:
    return sample.get("mentions") or []


# ---------------------------------------------------------------- spans <-> BIO

def _token_hit(offset: tuple[int, int], cs: int, ce: int) -> bool:
    """token 区间 [ts,te) 与字符区间 [cs,ce) 相交判定。空区间（特殊 token）永不命中。"""
    ts, te = offset
    return ts < te and ts < ce and cs < te


def char_span_to_token_span(
    offsets: list[tuple[int, int]], cs: int, ce: int
) -> tuple[int, int] | None:
    """字符 span -> token 级 [ts,te)（token 下标，含两端）。无命中返回 None。"""
    hits = [i for i, off in enumerate(offsets) if _token_hit(off, cs, ce)]
    if not hits:
        return None
    return hits[0], hits[-1] + 1


def token_span_to_char_span(
    offsets: list[tuple[int, int]], ts: int, te: int
) -> tuple[int, int]:
    """token 级 [ts,te) -> 字符区间（首 token 的 start 到末 token 的 end）。"""
    return offsets[ts][0], offsets[te - 1][1]


def spans_to_bio(
    offsets: list[tuple[int, int]], char_spans: Iterable[tuple[int, int]]
) -> list[str]:
    """字符 spans -> token 级 BIO（相邻同技能提及自然由后续 B 分隔）。"""
    tags = ["O"] * len(offsets)
    for cs, ce in sorted(char_spans):
        sp = char_span_to_token_span(offsets, cs, ce)
        if sp is None:
            continue
        ts, te = sp
        for i in range(ts, te):
            tags[i] = "B" if i == ts else "I"
    return tags


def bio_to_token_spans(tags: Iterable[str]) -> list[tuple[int, int]]:
    """BIO -> token 级 spans。孤立 I 视作新 span 开头（解码宽容）。"""
    spans = []
    ts = None
    last = None
    for i, t in enumerate(tags):
        if t == "B":
            if ts is not None:
                spans.append((ts, last + 1))
            ts, last = i, i
        elif t == "I":
            if ts is None:
                ts, last = i, i
            else:
                last = i
        else:
            if ts is not None:
                spans.append((ts, last + 1))
            ts = last = None
    if ts is not None:
        spans.append((ts, last + 1))
    return spans


def bio_to_char_spans(
    tags: Iterable[str], offsets: list[tuple[int, int]]
) -> list[tuple[int, int]]:
    """BIO + offsets -> 字符区间（特殊 token 的空区间 span 不会出现：B/I 不落在其上）。"""
    out = []
    for ts, te in bio_to_token_spans(tags):
        cs, ce = token_span_to_char_span(offsets, ts, te)
        if cs < ce:
            out.append((cs, ce))
    return out


# ---------------------------------------------------------------- smoke 用字符级 tokenizer

class CharTokenizer:
    """字符级 tokenizer（仅 smoke/单测）：从训练文本构建 char->id，
    含 [PAD][UNK][CLS][SEP]。接口对齐 HF fast tokenizer 的 encode 输出。"""

    PAD, UNK, CLS, SEP = 0, 1, 2, 3
    SPECIALS = ["[PAD]", "[UNK]", "[CLS]", "[SEP]"]
    pad_token_id = PAD
    cls_token_id = CLS
    sep_token_id = SEP

    def __init__(self, itos: list[str]):
        assert itos[:4] == self.SPECIALS, "itos 前四位必须是特殊 token"
        self.itos = list(itos)
        self.stoi = {c: i for i, c in enumerate(self.itos)}

    @classmethod
    def build(cls, texts: Iterable[str], max_chars: int = 4000) -> "CharTokenizer":
        seen: dict[str, None] = {}
        for t in texts:
            for ch in t:
                if ch not in seen:
                    seen[ch] = None
        vocab = cls.SPECIALS + [c for c in seen.keys()][:max_chars]
        return cls(vocab)

    @property
    def vocab_size(self) -> int:
        return len(self.itos)

    def encode(
        self, texts: list[str], max_len: int = 128
    ) -> dict[str, list]:
        """批量编码。返回 input_ids / attention_mask / offset_mapping / special_tokens_mask。
        offsets 与 HF 一致：特殊 token (0,0)，实 token (i, i+1)。"""
        enc = {"input_ids": [], "attention_mask": [], "offset_mapping": [], "special_tokens_mask": []}
        for text in texts:
            ids = [self.CLS]
            offs = [EMPTY_OFFSET]
            special = [1]
            for i, ch in enumerate(text[: max_len - 2]):
                ids.append(self.stoi.get(ch, self.UNK))
                offs.append((i, i + 1))
                special.append(0)
            ids.append(self.SEP)
            offs.append(EMPTY_OFFSET)
            special.append(1)
            enc["input_ids"].append(ids)
            enc["attention_mask"].append([1] * len(ids))
            enc["offset_mapping"].append(offs)
            enc["special_tokens_mask"].append(special)
        return enc

    def save(self, path: str | Path) -> None:
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"itos": self.itos}, f, ensure_ascii=False)

    @classmethod
    def load(cls, path: str | Path) -> "CharTokenizer":
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return cls(data["itos"])


# ---------------------------------------------------------------- 其它

def set_seed(seed: int) -> None:
    import torch

    random.seed(seed)
    try:
        import numpy as np

        np.random.seed(seed)
    except ImportError:
        pass
    torch.manual_seed(seed)
    torch.use_deterministic_algorithms(False)


def env_info(device=None) -> dict:
    """运行环境信息（写日志用）。device 可传 torch.device/字符串；缺省自动探测实际设备。"""
    import platform

    import torch

    dev = ensure_device(device) if device is not None else ensure_device("auto")
    info = {
        "python": platform.python_version(),
        "torch": torch.__version__,
        "device": str(dev),
        "cpu": platform.processor() or platform.machine(),
    }
    if dev.type == "cuda":
        info["cuda_device_name"] = torch.cuda.get_device_name(dev)
        info["cuda_capability"] = ".".join(map(str, torch.cuda.get_device_capability(dev)))
    return info


# ---------------------------------------------------------------- 设备选择与峰值内存（显式设备支持）

def ensure_device(device=None) -> "torch.device":
    """归一化设备参数为 torch.device。

    - None / "auto"：自动选择（CUDA 可用则 cuda，否则 cpu）；
    - 显式指定 CUDA 而 CUDA 不可用：抛 RuntimeError（不静默回退，保证远端 run 可审计）；
    - 显式指定 cpu：始终允许（CPU 回归路径）。
    """
    import torch

    if device is None or device == "auto":
        return torch.device("cuda" if torch.cuda.is_available() else "cpu")
    dev = torch.device(device)
    if dev.type == "cuda" and not torch.cuda.is_available():
        raise RuntimeError(
            f"显式指定的设备 {device!r} 不可用：当前环境 CUDA 不可用（若在远端注入卡，"
            "请检查 libcuda 注入与 TORCH_DEVICE_BACKEND_AUTOLOAD=0 设置）"
        )
    return dev


def peak_memory_stats(device=None) -> dict:
    """峰值内存记录：CUDA 记 max_memory_allocated/reserved（MB，即显存）；
    CPU 记进程峰值 RSS（尽力而为，跨平台）。字段不可得时为 None，不猜测。"""
    import torch

    dev = device if isinstance(device, torch.device) else (
        torch.device(device) if device is not None else None
    )
    out = {
        "device": str(dev) if dev is not None else None,
        "peak_vram_mb": None,
        "peak_vram_reserved_mb": None,
        "cpu_peak_rss_mb": None,
    }
    if dev is not None and dev.type == "cuda":
        out["peak_vram_mb"] = round(torch.cuda.max_memory_allocated(dev) / (1024 * 1024), 2)
        out["peak_vram_reserved_mb"] = round(torch.cuda.max_memory_reserved(dev) / (1024 * 1024), 2)
        return out
    out["cpu_peak_rss_mb"] = _peak_rss_mb()
    return out


def _peak_rss_mb():
    """进程峰值 RSS（MB）：resource（POSIX）→ ctypes psapi（Windows）→ None。"""
    try:
        import resource

        return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 2)
    except Exception:
        pass
    try:
        import ctypes
        from ctypes import wintypes as wt

        class _PMC(ctypes.Structure):
            _fields_ = [
                ("cb", wt.DWORD),
                ("PageFaultCount", wt.DWORD),
                ("PeakWorkingSetSize", ctypes.c_size_t),
                ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t),
                ("PeakPagefileUsage", ctypes.c_size_t),
            ]

        psapi = ctypes.WinDLL("psapi", use_last_error=True)
        psapi.GetProcessMemoryInfo.argtypes = [wt.HANDLE, ctypes.POINTER(_PMC), wt.DWORD]
        psapi.GetProcessMemoryInfo.restype = wt.BOOL
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        pmc = _PMC()
        pmc.cb = ctypes.sizeof(_PMC)
        handle = kernel32.GetCurrentProcess()
        if psapi.GetProcessMemoryInfo(wt.HANDLE(handle), ctypes.byref(pmc), pmc.cb):
            return round(pmc.PeakWorkingSetSize / (1024 * 1024), 2)
    except Exception:
        pass
    return None
