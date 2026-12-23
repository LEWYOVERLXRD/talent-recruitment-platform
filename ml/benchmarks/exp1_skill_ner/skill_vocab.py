"""Deterministic skill vocabulary + alias span scanner for Exp1/Exp2.

The scanner is shared by the dataset generator (for gold verification), the
rule/dictionary baselines and the smoke-mode toy models. It is case-sensitive
and uses longest-match-first so that aliases like ``PyTorch``/``torch`` or
``JavaScript``/``Java`` never produce overlapping spans.
"""
from __future__ import annotations

from typing import Dict, List, Tuple

# canonical skill -> ordered aliases (index 0 is the primary/display form,
# remaining entries are mixed-language aliases / abbreviations).
SKILL_ALIASES: Dict[str, List[str]] = {
    "python": ["Python", "python"],
    "java": ["Java"],
    "golang": ["Golang", "Go语言"],
    "cpp": ["C++"],
    "javascript": ["JavaScript", "JS"],
    "typescript": ["TypeScript", "TS"],
    "fastapi": ["FastAPI"],
    "flask": ["Flask"],
    "django": ["Django"],
    "springboot": ["Spring Boot", "SpringBoot"],
    "mysql": ["MySQL"],
    "postgresql": ["PostgreSQL", "Postgres", "PG"],
    "redis": ["Redis"],
    "mongodb": ["MongoDB", "Mongo"],
    "kafka": ["Kafka"],
    "rabbitmq": ["RabbitMQ"],
    "elasticsearch": ["Elasticsearch"],
    "docker": ["Docker"],
    "kubernetes": ["Kubernetes", "K8s"],
    "linux": ["Linux"],
    "git": ["Git"],
    "cicd": ["CI/CD", "持续集成"],
    "nginx": ["Nginx"],
    "pytorch": ["PyTorch", "torch"],
    "tensorflow": ["TensorFlow"],
    "transformers": ["Transformers", "Transformer"],
    "lora": ["LoRA"],
    "bert": ["BERT", "RoBERTa"],
    "yolo": ["YOLO"],
    "opencv": ["OpenCV"],
    "numpy": ["NumPy", "numpy"],
    "pandas": ["Pandas"],
    "spark": ["Spark", "PySpark"],
    "flink": ["Flink"],
    "hive": ["Hive"],
    "vue": ["Vue", "Vue.js", "Vue3"],
    "react": ["React"],
    "webpack": ["Webpack", "Vite"],
    "nodejs": ["Node.js", "NodeJS"],
    "graphql": ["GraphQL"],
    "grpc": ["gRPC"],
}

SKILLS: List[str] = sorted(SKILL_ALIASES.keys())

# alias string -> canonical skill (built once)
ALIAS_TO_SKILL: Dict[str, str] = {
    alias: skill for skill, aliases in SKILL_ALIASES.items() for alias in aliases
}


def _is_ascii_word_char(ch: str) -> bool:
    return ch.isascii() and (ch.isalnum() or ch == "_")


def _boundary_ok(text: str, start: int, end: int) -> bool:
    alias = text[start:end]
    if alias[0].isascii() and _is_ascii_word_char(alias[0]):
        if start > 0 and _is_ascii_word_char(text[start - 1]):
            return False
    if alias[-1].isascii() and _is_ascii_word_char(alias[-1]):
        if end < len(text) and _is_ascii_word_char(text[end]):
            return False
    return True


def find_alias_spans(text: str) -> List[Dict[str, object]]:
    """Return non-overlapping alias spans sorted by start offset.

    Each item: ``{"start", "end", "text", "skill"}``.
    """
    candidates: List[Tuple[int, int, str, str]] = []
    for alias, skill in ALIAS_TO_SKILL.items():
        start = 0
        while True:
            idx = text.find(alias, start)
            if idx < 0:
                break
            end = idx + len(alias)
            if _boundary_ok(text, idx, end):
                candidates.append((idx, end, skill, alias))
            start = idx + 1
    # longest alias first, then earliest start, then lexicographic for determinism
    candidates.sort(key=lambda c: (-(c[1] - c[0]), c[0], c[3]))
    chosen: List[Tuple[int, int, str, str]] = []
    for cand in candidates:
        s, e = cand[0], cand[1]
        if any(s < ce and cs < e for cs, ce, _, _ in chosen):
            continue
        chosen.append(cand)
    chosen.sort(key=lambda c: (c[0], c[1]))
    return [
        {"start": s, "end": e, "text": text[s:e], "skill": skill}
        for s, e, skill, _alias in chosen
    ]


def canonicalize_skill(name: str) -> str:
    """Map an alias / canonical name to the canonical skill name."""
    name = str(name).strip()
    if name in SKILL_ALIASES:
        return name
    if name in ALIAS_TO_SKILL:
        return ALIAS_TO_SKILL[name]
    low = name.lower()
    for alias, skill in ALIAS_TO_SKILL.items():
        if alias.lower() == low:
            return skill
    return low
