"""公共敏感联系方式脱敏工具：供召回、人岗匹配与面试题链路共享。"""
import re

_MOBILE_RE = re.compile(r"(?<!\d)(?:\+?86[\s.-]?)?1[3-9]\d(?:[\s.-]?\d){8}(?!\d)")
_LANDLINE_RE = re.compile(
    r"(?<!\d)(?:\(?0\d{2,3}\)?[\s.-]?\d{3,4}[\s.-]?\d{4}|(?:400|800)[\s.-]?\d{3}[\s.-]?\d{4})(?!\d)"
)
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_UNICODE_HYPHENS = frozenset("\u2010\u2011\u2012\u2013\u2014\u2015\u2212\uff0d")
_UNICODE_DOTS = frozenset("。·•")


def _normalize_for_contact_scan(text: str) -> str:
    """生成与原文等长的半角/标准连字符探测串，仅用于定位联系方式区间。"""
    chars: list[str] = []
    for ch in text:
        code = ord(ch)
        if ch in _UNICODE_HYPHENS:
            chars.append("-")
        elif ch in _UNICODE_DOTS:
            chars.append(".")
        elif code == 0x3000:
            chars.append(" ")
        elif 0xFF01 <= code <= 0xFF5E:
            chars.append(chr(code - 0xFEE0))
        else:
            chars.append(ch)
    return "".join(chars)


def sanitize_text(text: str | None, max_len: int = 6000) -> str:
    """移除自由文本中的常见邮箱、手机号与座机（含全角、Unicode 连字符、点分组），保留原有非联系方式文本。"""
    if not text:
        return ""
    raw = str(text)
    probe = _normalize_for_contact_scan(raw)
    spans: list[tuple[int, int, str]] = []
    for m in _EMAIL_RE.finditer(probe):
        spans.append((m.start(), m.end(), "[已脱敏邮箱]"))
    for pattern in (_MOBILE_RE, _LANDLINE_RE):
        for m in pattern.finditer(probe):
            spans.append((m.start(), m.end(), "[已脱敏电话]"))

    if not spans:
        return raw.strip()[:max_len]

    spans.sort(key=lambda item: (item[0], -(item[1] - item[0])))
    parts: list[str] = []
    cursor = 0
    for start, end, repl in spans:
        if start < cursor:
            continue
        parts.append(raw[cursor:start])
        parts.append(repl)
        cursor = end
    parts.append(raw[cursor:])
    return "".join(parts).strip()[:max_len]
