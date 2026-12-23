"""Deterministic pure-Python context heuristics.

Used by:
- ``run_exp1.py --smoke`` (toy backend, strong context classifier);
- ``run_exp2.py`` mock LLM backend (strong classifier emitting JSON evidence);
- ``run_exp2.py`` small-model smoke simulator (deliberately weaker, emits
  calibrated confidence scores so the cascade routing can be exercised on CPU
  without torch).

Production GPU runs replace the small-model simulator with a real LoRA model
and the mock LLM with a real LLM backend; the heuristics only power CPU smoke
tests and baselines.
"""
from __future__ import annotations

from typing import Any, Dict, List, Tuple

from ml.benchmarks.exp1_skill_ner.skill_vocab import find_alias_spans

NEG_CUES = [
    "未在生产",
    "仅了解",
    "仅停留在概念",
    "没有真实项目",
    "只有理论学习",
    "只有课程层面",
    "尚未在",
    "只阅读过",
    "未参与过",
    "仅限课堂",
    "没有实际开发",
    "没有实际使用经验",
]
PLAN_CUES = [
    "计划",
    "打算",
    "准备学习",
    "准备深入",
    "正在制定学习计划",
    "希望后续",
]
TEAM_CUES = ["团队同事", "团队其他成员", "资深同事", "由团队", "其他成员"]
PERSONAL_CUES = [
    "本人负责",
    "我主要负责",
    "本人只参与",
    "本人则",
    "我负责",
    "本人只负责",
    "我承担",
]

# weak small-model simulator cue sets (captured by smoke tests only)
SMALL_NEG_CUES = ["未在生产", "仅了解", "仅停留在概念", "仅限课堂"]
SMALL_PLAN_CUES = ["计划", "打算"]
UNCERTAIN_CHARS = ["未", "没有", "尚未", "学习", "计划", "打算", "团队", "同事"]

SHORT_ALIASES = {
    "JS",
    "TS",
    "PG",
    "K8s",
    "torch",
    "Mongo",
    "Vue3",
    "NodeJS",
    "SpringBoot",
    "Go语言",
    "Transformer",
    "PySpark",
    "RoBERTa",
    "Vite",
    "Postgres",
    "numpy",
    "python",
    "持续集成",
}


def _sentence_bounds(text: str, pos: int) -> Tuple[int, int]:
    start = 0
    for sep in ("。", "\n"):
        idx = text.rfind(sep, 0, pos)
        if idx >= 0 and idx + 1 > start:
            start = idx + 1
    end = len(text)
    for sep in ("。", "\n"):
        idx = text.find(sep, pos)
        if idx >= 0 and idx + 1 < end:
            end = idx + 1 if sep == "。" else idx
    return start, end


def _clause_bounds(text: str, pos: int, sent: Tuple[int, int]) -> Tuple[int, int]:
    s_start, s_end = sent
    start = s_start
    for sep in ("，", "；", "。", "\n"):
        idx = text.rfind(sep, s_start, pos)
        if idx >= 0 and idx + 1 > start:
            start = idx + 1
    end = s_end
    for sep in ("，", "；", "。", "\n"):
        idx = text.find(sep, pos, s_end)
        if idx >= 0 and idx < end:
            end = idx
    return start, end


def _sentence_text(text: str, pos: int) -> str:
    s, e = _sentence_bounds(text, pos)
    return text[s:e]


def _clause_text(text: str, pos: int) -> str:
    sent = _sentence_bounds(text, pos)
    cs, ce = _clause_bounds(text, pos, sent)
    return text[cs:ce]


def classify_strong(text: str, mention: Dict[str, Any]) -> Tuple[str, float]:
    """Strong sentence-level context classifier used by the toy model / mock LLM."""
    pos = int(mention["start"])
    sentence = _sentence_text(text, pos)
    clause = _clause_text(text, pos)
    if any(cue in sentence for cue in PLAN_CUES):
        return "learning_plan", 0.94
    if any(cue in sentence for cue in NEG_CUES):
        return "negation", 0.96
    if any(cue in sentence for cue in TEAM_CUES):
        if any(cue in clause for cue in PERSONAL_CUES) and not any(
            cue in clause for cue in TEAM_CUES
        ):
            return "explicit_use", 0.93
        return "team_other", 0.92
    return "explicit_use", 0.90


def predict_toy(text: str) -> List[Dict[str, Any]]:
    """Toy backend for Exp1 smoke: strong heuristic span + context extraction."""
    out: List[Dict[str, Any]] = []
    for sp in find_alias_spans(text):
        m = {"start": sp["start"], "end": sp["end"]}
        label, conf = classify_strong(text, m)
        out.append(
            {
                "start": int(sp["start"]),
                "end": int(sp["end"]),
                "text": sp["text"],
                "skill": sp["skill"],
                "context": label,
                "confidence": conf,
            }
        )
    return out


def predict_small_model_sim(text: str) -> List[Dict[str, Any]]:
    """Weaker small-model simulator with calibrated confidence (Exp2 smoke).

    Deliberate limitations (for cascade routing tests only):
    - clause-level negation/plan detection misses clause-split negations/plans;
    - no team-vs-personal responsibility logic (team mentions become explicit
      positives with mid confidence);
    - uncertain contexts receive lower confidence so they can be routed to the
      LLM in the cascade.
    """
    spans = find_alias_spans(text)
    out: List[Dict[str, Any]] = []
    n_spans = len(spans)
    for sp in spans:
        pos = int(sp["start"])
        sentence = _sentence_text(text, pos)
        clause = _clause_text(text, pos)
        if any(cue in clause for cue in SMALL_NEG_CUES):
            label, conf = "negation", 0.93
        elif any(cue in clause for cue in SMALL_PLAN_CUES):
            label, conf = "learning_plan", 0.91
        elif any(cue in sentence for cue in TEAM_CUES):
            # small model lacks team-scope reasoning: treats as personal usage
            label, conf = "explicit_use", 0.62
        else:
            label = "explicit_use"
            if any(ch in sentence for ch in UNCERTAIN_CHARS):
                conf = 0.56
            elif sp["text"] in SHORT_ALIASES or n_spans >= 4:
                conf = 0.72
            else:
                conf = 0.90
        out.append(
            {
                "start": int(sp["start"]),
                "end": int(sp["end"]),
                "text": sp["text"],
                "skill": sp["skill"],
                "context": label,
                "confidence": conf,
            }
        )
    return out


def doc_confidence(preds: List[Dict[str, Any]]) -> float:
    """Document-level confidence = min span confidence (empty -> 0.99)."""
    if not preds:
        return 0.99
    return float(min(p.get("confidence", 0.0) for p in preds))


def llm_mock_response(text: str) -> Dict[str, Any]:
    """Deterministic mock of an LLM extraction answer with evidence clauses."""
    skills: List[Dict[str, Any]] = []
    for sp in find_alias_spans(text):
        pos = int(sp["start"])
        label, _conf = classify_strong(text, {"start": pos})
        evidence = _clause_text(text, pos).strip()
        if not evidence or sp["text"] not in evidence:
            evidence = _sentence_text(text, pos).strip()
        # For team clauses the clause text directly names teammates; for
        # explicit clauses it names the candidate. Keep evidence verbatim.
        skills.append(
            {
                "name": sp["text"],
                "evidence": evidence,
                "context": label,
            }
        )
    return {"skills": skills}
