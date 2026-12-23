"""LLM prompt construction, strict JSON parsing and verbatim span tracing for Exp2."""
from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Tuple

from ml.benchmarks.exp1_skill_ner.skill_vocab import (
    ALIAS_TO_SKILL,
    canonicalize_skill,
    find_alias_spans,
)

ALLOWED_CONTEXTS = ["explicit_use", "team_other", "negation", "learning_plan"]

SYSTEM_PROMPT = (
    "你是一个严谨的中文技术简历技能抽取器。请从简历片段中抽取所有技能实体提及，并判断每条的语境标签。\n"
    "语境标签定义：\n"
    "- explicit_use: 候选人本人明确在生产环境/项目中实际使用过该技能；\n"
    "- team_other: 该技能由团队同事或其他成员负责，不是候选人本人职责；\n"
    "- negation: 候选人未在生产使用、仅了解概念、只读过文档或仅限课堂练习；\n"
    "- learning_plan: 候选人计划学习、打算学习或正在自学，尚未实际使用。\n"
    "只输出一个 JSON 对象，格式严格如下，不要输出任何其他文字或 Markdown 代码块：\n"
    '{"skills":[{"name":"原文中的技能名称","evidence":"从原文逐字复制的完整分句","context":"explicit_use"}]}\n'
    "约束：\n"
    "1) name 必须是原文中出现的技能别名（如 K8s、PyTorch、FastAPI），不得改写；\n"
    "2) evidence 必须逐字复制自原文，且包含 name，不得增删字符；\n"
    "3) context 只能取 explicit_use / team_other / negation / learning_plan 之一；\n"
    "4) 同一分句含多个技能时，请分别列出每个技能；无技能时输出 {\"skills\":[]}。"
)

# Handcrafted few-shot examples (not taken from the frozen Exp1 test set).
FEW_SHOT_EXAMPLES: List[Tuple[str, Dict[str, Any]]] = [
    (
        "本人使用 Python 和 FastAPI 开发了内部工单系统，负责接口设计与性能优化。",
        {
            "skills": [
                {"name": "Python", "evidence": "本人使用 Python 和 FastAPI 开发了内部工单系统", "context": "explicit_use"},
                {"name": "FastAPI", "evidence": "本人使用 Python 和 FastAPI 开发了内部工单系统", "context": "explicit_use"},
            ]
        },
    ),
    (
        "团队同事负责 Kubernetes 集群运维，本人负责 Redis 缓存模块开发。\n本人仅了解 Kafka 的基本概念，未在生产环境中实际使用过。",
        {
            "skills": [
                {"name": "Kubernetes", "evidence": "团队同事负责 Kubernetes 集群运维", "context": "team_other"},
                {"name": "Redis", "evidence": "本人负责 Redis 缓存模块开发", "context": "explicit_use"},
                {"name": "Kafka", "evidence": "本人仅了解 Kafka 的基本概念，未在生产环境中实际使用过", "context": "negation"},
            ]
        },
    ),
    (
        "下一步计划系统学习 Vue3，并在后续项目中尝试实践。",
        {
            "skills": [
                {"name": "Vue3", "evidence": "下一步计划系统学习 Vue3", "context": "learning_plan"},
            ]
        },
    ),
]


def build_messages(text: str, shot: int = 0) -> List[Dict[str, str]]:
    messages: List[Dict[str, str]] = [{"role": "system", "content": SYSTEM_PROMPT}]
    n_shot = 3 if int(shot) >= 3 else 0
    for example_text, answer in FEW_SHOT_EXAMPLES[:n_shot]:
        messages.append({"role": "user", "content": f"简历片段：\n{example_text}"})
        messages.append(
            {"role": "assistant", "content": json.dumps(answer, ensure_ascii=False)}
        )
    messages.append({"role": "user", "content": f"简历片段：\n{text}"})
    return messages


def build_prompt(text: str, shot: int = 0) -> str:
    parts = []
    for m in build_messages(text, shot=shot):
        parts.append(f"[{m['role']}]\n{m['content']}")
    parts.append("[assistant]")
    return "\n\n".join(parts)


def estimate_tokens(text: str) -> int:
    """Rough deterministic token estimate (CJK chars ~1 token, ASCII ~0.75)."""
    if not text:
        return 0
    cjk = sum(1 for ch in text if ord(ch) >= 0x2E80)
    other = len(text) - cjk
    return int(round(cjk + other / 1.3))


class LLMResponseError(ValueError):
    pass


_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE | re.DOTALL)


def parse_llm_json(raw: str) -> List[Dict[str, Any]]:
    """Strictly parse an LLM answer into a list of skill items.

    Accepts a bare JSON object, optionally wrapped in a single Markdown code
    fence. Extra prose around the JSON is tolerated only if exactly one JSON
    object substring can be recovered; malformed output raises
    ``LLMResponseError``.
    """
    if not isinstance(raw, str) or not raw.strip():
        raise LLMResponseError("empty response")
    text = raw.strip()
    text = _FENCE_RE.sub("", text).strip()
    try:
        obj = json.loads(text)
    except Exception:
        start = text.find("{")
        end = text.rfind("}")
        if start < 0 or end <= start:
            raise LLMResponseError("no JSON object found in response")
        try:
            obj = json.loads(text[start : end + 1])
        except Exception as exc:
            raise LLMResponseError(f"invalid JSON: {exc}") from exc
    if not isinstance(obj, dict) or "skills" not in obj or not isinstance(obj["skills"], list):
        raise LLMResponseError("JSON schema must be {\"skills\": [...]}")
    items: List[Dict[str, Any]] = []
    for idx, item in enumerate(obj["skills"]):
        if not isinstance(item, dict):
            raise LLMResponseError(f"skills[{idx}] is not an object")
        for field in ("name", "evidence", "context"):
            if field not in item or not isinstance(item[field], str) or not item[field].strip():
                raise LLMResponseError(f"skills[{idx}] missing/invalid field {field!r}")
        items.append(
            {
                "name": item["name"].strip(),
                "evidence": item["evidence"],
                "context": item["context"].strip(),
            }
        )
    return items


def _find_skill_span_in_evidence(evidence: str, name: str) -> Tuple[int, int, str] | None:
    """Locate the skill mention inside the evidence substring (alias aware).

    Prefers an alias span whose literal text equals ``name``; falls back to
    any span with the same canonical skill (e.g. LLM wrote the canonical
    name instead of the surface alias). Boundary-aware scanning prevents
    ``Java`` from matching inside ``JavaScript``.
    """
    canon = canonicalize_skill(name)
    spans = find_alias_spans(evidence)
    for sp in spans:
        if sp["text"] == name and sp["skill"] == canon:
            return int(sp["start"]), int(sp["end"]), sp["skill"]
    for sp in spans:
        if sp["skill"] == canon:
            return int(sp["start"]), int(sp["end"]), sp["skill"]
    # Unknown skill name not in vocab: require a verbatim, boundary-safe hit
    idx = evidence.find(name)
    if idx >= 0 and name:
        before_ok = idx == 0 or not (name[0].isascii() and name[0].isalnum() and evidence[idx - 1].isascii() and evidence[idx - 1].isalnum())
        end = idx + len(name)
        after_ok = end >= len(evidence) or not (name[-1].isascii() and name[-1].isalnum() and evidence[end].isascii() and evidence[end].isalnum())
        if before_ok and after_ok:
            return idx, end, canon
    return None


def trace_spans(
    text: str,
    items: List[Dict[str, Any]],
) -> Tuple[List[Dict[str, Any]], Dict[str, int]]:
    """Validate verbatim evidence and trace each item back to original offsets.

    Returns ``(predictions, stats)`` where each prediction is
    ``{"start","end","skill","context","text","name","evidence"}``.
    Items whose evidence is not a verbatim substring of ``text``, whose name
    cannot be located inside the evidence, or whose context label is invalid
    are dropped and counted in ``stats``.
    """
    preds: List[Dict[str, Any]] = []
    stats = {
        "raw_items": len(items),
        "valid_spans": 0,
        "trace_failures": 0,
        "invalid_context": 0,
        "duplicates": 0,
    }
    seen: set = set()
    for item in items:
        context = item.get("context", "")
        if context not in ALLOWED_CONTEXTS:
            stats["invalid_context"] += 1
            continue
        name = item.get("name", "")
        evidence = item.get("evidence", "")
        if not evidence or evidence not in text:
            stats["trace_failures"] += 1
            continue
        located = _find_skill_span_in_evidence(evidence, name)
        if located is None:
            stats["trace_failures"] += 1
            continue
        rel_start, rel_end, skill = located
        # Find the evidence occurrence in the original text; prefer the one
        # whose name occurrence matches, deterministic first occurrence.
        ev_start = text.find(evidence)
        start = ev_start + rel_start
        end = ev_start + rel_end
        if text[start:end] != evidence[rel_start:rel_end]:
            stats["trace_failures"] += 1
            continue
        key = (start, end, skill)
        if key in seen:
            stats["duplicates"] += 1
            continue
        seen.add(key)
        preds.append(
            {
                "start": int(start),
                "end": int(end),
                "skill": skill,
                "context": context,
                "text": text[start:end],
                "name": name,
                "evidence": evidence,
            }
        )
    preds.sort(key=lambda p: (p["start"], p["end"]))
    stats["valid_spans"] = len(preds)
    return preds, stats
