"""AI 混合语义召回（以岗找人 Top-K）的输入输出白名单契约。"""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

RecallMode = Literal["hybrid", "semantic", "lexical"]


class CandidateRecallRequest(BaseModel):
    """召回请求：Top-K 数量与检索模式。"""

    model_config = ConfigDict(extra="forbid")

    top_k: int = Field(10, ge=1, le=50)
    mode: RecallMode = "hybrid"


class RecallCandidateItem(BaseModel):
    """单个候选人的三路可解释打分结果。"""

    candidate_id: int
    candidate_name: str
    current_position: str | None = None
    current_company: str | None = None
    years_of_experience: int | None = None
    education: str | None = None
    expected_location: str | None = None
    primary_resume_id: int | None = None
    primary_resume_parsed: bool = False
    hybrid_score: float
    semantic_score: float
    skill_score: float
    meta_score: float
    matched_confirmed_skills: list[str] = Field(default_factory=list)
    matched_unreviewed_skills: list[str] = Field(default_factory=list)
    excluded_rejected_skills: list[str] = Field(default_factory=list)
    has_extracted_skills: bool = False
    reason_summary: str


class CandidateRecallResponse(BaseModel):
    """召回响应：池规模、引擎标识、岗位关键词与 Top-K 列表。"""

    model_config = ConfigDict(protected_namespaces=())

    job_id: int
    job_version: int
    job_title: str
    mode: RecallMode
    retrieval_backend: Literal["bge_local", "lexical_fallback"]
    model_used: str
    pool_size: int
    elapsed_ms: float
    job_keywords: list[str] = Field(default_factory=list)
    items: list[RecallCandidateItem] = Field(default_factory=list)
