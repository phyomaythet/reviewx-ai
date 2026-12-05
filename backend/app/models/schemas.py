"""Pydantic v2 models defining the ReviewX AI API & SSE event contracts."""

from __future__ import annotations

from typing import Any, Literal, Optional
from pydantic import BaseModel, Field


# --- Domain Extraction Schemas ---


class Citation(BaseModel):
    title: str
    url: str


class Claim(BaseModel):
    id: str
    text: str
    metric: Optional[str] = None
    category: str = "empirical"


class Methodology(BaseModel):
    dataset_size: str
    validation_strategy: str
    model_architecture: str
    baselines: list[str] = Field(default_factory=list)


class Assumption(BaseModel):
    id: str
    text: str
    risk_level: Literal["low", "medium", "high"]


class ExtractedProposal(BaseModel):
    claims: list[Claim] = Field(default_factory=list)
    methodology: Methodology
    assumptions: list[Assumption] = Field(default_factory=list)


# --- Specialist Agent Schemas ---


class ClaimAssessment(BaseModel):
    claim_id: str
    stance: Literal["support", "question", "refute"]
    severity: Literal["low", "medium", "high", "critical"]
    rationale: str
    citations: list[Citation] = Field(default_factory=list)


class AgentFinding(BaseModel):
    agent_id: str
    agent_name: str
    dimension: str
    score: int = Field(ge=0, le=100)
    severity: Literal["low", "medium", "high", "critical"]
    summary: str
    claim_assessments: list[ClaimAssessment] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)


# --- Adversarial Debate Schemas ---


class DebateTurn(BaseModel):
    turn_id: str
    round: Literal[1, 2, 3]
    claim_id: str
    from_agent: str
    to_agent: str
    stance: Literal["challenge", "counter", "verify"]
    message: str
    citations: list[Citation] = Field(default_factory=list)


# --- Review Chair & Delta Schemas ---


class PrioritizedRevision(BaseModel):
    id: str
    priority: Literal["P0", "P1", "P2"]
    title: str
    rationale: str
    suggested_edit: str
    target_section: str


class DimensionScores(BaseModel):
    scientific: int = Field(ge=0, le=100)
    evidence: int = Field(ge=0, le=100)
    risk: int = Field(ge=0, le=100)
    innovation: int = Field(ge=0, le=100)


class ChairVerdict(BaseModel):
    readiness_score: int = Field(ge=0, le=100)
    dimension_scores: DimensionScores
    executive_summary: str
    consensus_points: list[str] = Field(default_factory=list)
    unresolved_risks: list[str] = Field(default_factory=list)
    prioritized_revisions: list[PrioritizedRevision] = Field(default_factory=list)


class VersionDelta(BaseModel):
    previous_session_id: str
    previous_version: int
    current_version: int
    previous_score: int
    current_score: int
    score_delta: int
    dimension_deltas: dict[str, int]
    resolved_issues: list[str] = Field(default_factory=list)
    remaining_issues: list[str] = Field(default_factory=list)


# --- SSE & Review Session Schemas ---


class SSEEvent(BaseModel):
    id: str
    type: str
    timestamp: str
    agent_id: Optional[str] = None
    payload: dict[str, Any] = Field(default_factory=dict)


class ReviewSession(BaseModel):
    session_id: str
    version: int = 1
    parent_session_id: Optional[str] = None
    title: str
    content: str
    status: Literal["queued", "running", "completed", "error"] = "queued"
    created_at: str
    enable_audio: bool = False
    extracted: Optional[ExtractedProposal] = None
    findings: list[AgentFinding] = Field(default_factory=list)
    debates: list[DebateTurn] = Field(default_factory=list)
    verdict: Optional[ChairVerdict] = None
    delta: Optional[VersionDelta] = None
    events: list[SSEEvent] = Field(default_factory=list)


# --- API Request / Response Schemas ---


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"
    mode: Literal["live", "simulation"]
    model: str
    tts_model: str
    audio_available: bool = True


class SampleProposal(BaseModel):
    id: str
    title: str
    domain: str
    description: str
    content: str
    revised_content: str


class SamplesResponse(BaseModel):
    samples: list[SampleProposal]


class UploadResponse(BaseModel):
    filename: str
    format: str
    title: str
    content: str
    char_count: int


class ExportProposalRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=300)
    content: str = Field(..., min_length=1)
    format: Literal["md", "docx", "pdf"] = "pdf"
    session_id: Optional[str] = None
    include_review_appendix: bool = True


class CreateReviewRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=300)
    content: str = Field(..., min_length=20)
    parent_session_id: Optional[str] = None
    enable_audio: bool = False


class CreateReviewResponse(BaseModel):
    session_id: str
    version: int
    status: Literal["queued", "running", "completed", "error"] = "queued"


class ReviewListResponse(BaseModel):
    sessions: list[ReviewSession]


class AudioBriefingRequest(BaseModel):
    session_id: str
    mode: Literal["summary", "debate"] = "summary"


class AudioSegment(BaseModel):
    speaker_id: str
    speaker_name: str
    text: str


class AudioBriefingResponse(BaseModel):
    session_id: str
    mode: Literal["summary", "debate"]
    audio_base64: Optional[str] = None
    mime_type: Optional[str] = None
    fallback_speech: bool = True
    audio_source: Literal["gemini_live", "gemini_tts", "browser_speech"] = "browser_speech"
    fallback_reason: Optional[str] = None
    segments: list[AudioSegment] = Field(default_factory=list)


class AudioTranscribeResponse(BaseModel):
    transcript: str
    suggested_revision: Optional[str] = None
    mode: Literal["live", "simulation"]
