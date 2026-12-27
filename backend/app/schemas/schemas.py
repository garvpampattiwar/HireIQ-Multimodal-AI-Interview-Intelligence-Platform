from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

EmailStr = str
_EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


# ---------------------------------------------------------------------------
# Generic / Pagination
# ---------------------------------------------------------------------------
class PaginatedResponse(BaseModel):
    items: list[Any]
    total: int
    page: int
    page_size: int
    total_pages: int


# ---------------------------------------------------------------------------
# Auth
# ---------------------------------------------------------------------------
class LoginRequest(BaseModel):
    email: EmailStr = Field(min_length=5, max_length=255, pattern=_EMAIL_PATTERN)
    password: str = Field(min_length=1, max_length=256)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    email: str
    full_name: str
    role: str
    is_active: bool
    created_at: datetime


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


# ---------------------------------------------------------------------------
# Rubric YAML Schema & API Schemas
# ---------------------------------------------------------------------------
class RubricCriterion(BaseModel):
    key: str = Field(min_length=2, max_length=64, pattern=r"^[a-z][a-z0-9_]*$")
    name: str = Field(min_length=2, max_length=120)
    weight: float = Field(gt=0.0, le=1.0)
    description: str = Field(min_length=5, max_length=800)
    strong_example: str = Field(min_length=5, max_length=800)
    weak_example: str = Field(min_length=5, max_length=800)


class RubricThresholds(BaseModel):
    proceed: float = Field(default=75.0, ge=0.0, le=100.0)
    hold: float = Field(default=50.0, ge=0.0, le=100.0)

    @model_validator(mode="after")
    def check_order(self) -> "RubricThresholds":
        if self.hold >= self.proceed:
            raise ValueError("hold threshold must be strictly lower than proceed threshold")
        return self


class RubricDefinition(BaseModel):
    slug: str = Field(min_length=2, max_length=100, pattern=r"^[a-z0-9][a-z0-9_-]*$")
    name: str = Field(min_length=2, max_length=200)
    question_type: str = Field(min_length=2, max_length=50)
    version: int = Field(default=1, ge=1)
    description: str = Field(default="", max_length=1000)
    thresholds: RubricThresholds = Field(default_factory=RubricThresholds)
    criteria: list[RubricCriterion] = Field(min_length=1, max_length=12)

    @model_validator(mode="after")
    def validate_weights_and_keys(self) -> "RubricDefinition":
        keys = [c.key for c in self.criteria]
        if len(keys) != len(set(keys)):
            raise ValueError("criterion keys must be unique")
        total = sum(c.weight for c in self.criteria)
        if abs(total - 1.0) > 0.02:
            raise ValueError(f"criterion weights must sum to 1.0 (got {total:.3f})")
        return self


class RubricValidateRequest(BaseModel):
    yaml_content: str | None = None
    definition: RubricDefinition | None = None


class RubricCreateRequest(BaseModel):
    yaml_content: str | None = None
    definition: RubricDefinition | None = None

    @model_validator(mode="after")
    def one_required(self) -> "RubricCreateRequest":
        if not self.yaml_content and self.definition is None:
            raise ValueError("Either yaml_content or definition is required")
        return self


class RubricOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    slug: str
    name: str
    question_type: str
    version: int
    description: str
    yaml_content: str
    criteria_json: list[dict[str, Any]]
    thresholds_json: dict[str, Any]
    is_active: bool
    created_at: datetime
    updated_at: datetime


# ---------------------------------------------------------------------------
# Strict LLM Evaluation Output Schema (NEVER bypass validation!)
# ---------------------------------------------------------------------------
class LLMCriterionScore(BaseModel):
    model_config = ConfigDict(extra="forbid")

    criterion_key: str = Field(min_length=1, max_length=64)
    score: float = Field(ge=0.0, le=5.0)
    rationale: str = Field(min_length=3, max_length=800)
    evidence: str = Field(default="", max_length=500)


class LLMEvaluationOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    criterion_scores: list[LLMCriterionScore] = Field(min_length=1)
    summary: str = Field(min_length=5, max_length=1200)
    strengths: list[str] = Field(default_factory=list, max_length=10)
    gaps: list[str] = Field(default_factory=list, max_length=10)
    evidence_quotes: list[str] = Field(default_factory=list, max_length=10)
    prompt_injection_detected: bool = False

    def validate_against_rubric(self, expected_keys: list[str]) -> None:
        got_keys = [item.criterion_key for item in self.criterion_scores]
        if len(got_keys) != len(set(got_keys)):
            raise ValueError("Duplicate criterion_key entries in LLM output")
        if set(got_keys) != set(expected_keys):
            missing = sorted(set(expected_keys) - set(got_keys))
            extra = sorted(set(got_keys) - set(expected_keys))
            raise ValueError(
                f"Criterion key mismatch: missing={missing}, unexpected={extra}"
            )


# ---------------------------------------------------------------------------
# Questions & Interviews
# ---------------------------------------------------------------------------
class QuestionCreate(BaseModel):
    prompt_text: str = Field(min_length=5, max_length=2000)
    question_type: str = Field(default="technical", min_length=2, max_length=50)
    time_limit_sec: int = Field(default=180, ge=30, le=900)
    order_index: int = Field(default=0, ge=0)
    interview_id: UUID | None = None
    rubric_id: UUID | None = None
    is_bank_item: bool = False
    tags: list[str] = Field(default_factory=list, max_length=12)


class QuestionUpdate(BaseModel):
    prompt_text: str | None = Field(default=None, min_length=5, max_length=2000)
    question_type: str | None = None
    time_limit_sec: int | None = Field(default=None, ge=30, le=900)
    order_index: int | None = Field(default=None, ge=0)
    rubric_id: UUID | None = None
    is_bank_item: bool | None = None
    tags: list[str] | None = None


class QuestionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    interview_id: UUID | None
    rubric_id: UUID | None
    prompt_text: str
    question_type: str
    time_limit_sec: int
    order_index: int
    is_bank_item: bool
    tags_json: list[str]
    created_at: datetime


class InterviewCreate(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    role_name: str = Field(min_length=2, max_length=160)
    description: str = Field(default="", max_length=2000)
    default_time_limit_sec: int = Field(default=180, ge=30, le=900)
    rubric_id: UUID | None = None
    questions: list[QuestionCreate] = Field(default_factory=list)


class InterviewUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=200)
    role_name: str | None = Field(default=None, min_length=2, max_length=160)
    description: str | None = None
    default_time_limit_sec: int | None = Field(default=None, ge=30, le=900)
    rubric_id: UUID | None = None
    is_active: bool | None = None


class InterviewOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    title: str
    role_name: str
    description: str
    default_time_limit_sec: int
    rubric_id: UUID | None
    is_active: bool
    created_at: datetime
    questions: list[QuestionOut] = Field(default_factory=list)


class ReorderQuestionsRequest(BaseModel):
    question_ids: list[UUID] = Field(min_length=1)


# ---------------------------------------------------------------------------
# Sessions & Candidate Public Flow
# ---------------------------------------------------------------------------
class SessionCreateRequest(BaseModel):
    interview_id: UUID
    candidate_name: str = Field(min_length=2, max_length=160)
    candidate_email: EmailStr = Field(min_length=5, max_length=255, pattern=_EMAIL_PATTERN)
    applied_role: str | None = None
    notes: str = Field(default="", max_length=1000)
    expires_in_hours: int = Field(default=168, ge=1, le=720)


class SessionCreatedResponse(BaseModel):
    session_id: UUID
    candidate_id: UUID
    interview_id: UUID
    interview_link: str
    access_token: str
    expires_at: datetime | None


class PublicQuestionOut(BaseModel):
    id: UUID
    prompt_text: str
    question_type: str
    time_limit_sec: int
    order_index: int
    submitted: bool = False
    response_status: str | None = None


class PipelineEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    response_id: UUID | None
    stage: str
    status: str
    celery_task_id: str | None
    duration_ms: int | None
    message: str
    created_at: datetime


class PublicSessionOut(BaseModel):
    session_id: UUID
    interview_title: str
    role_name: str
    candidate_name: str
    status: str
    questions: list[PublicQuestionOut]
    started_at: datetime | None
    completed_at: datetime | None
    expires_at: datetime | None


class UploadAnswerAccepted(BaseModel):
    response_id: UUID
    question_id: UUID
    task_id: str
    status: str = "uploaded"


class PublicSessionStatusOut(BaseModel):
    session_id: UUID
    status: str
    responses: list[dict[str, Any]]
    pipeline_events: list[PipelineEventOut]
    report_ready: bool


# ---------------------------------------------------------------------------
# Manager Dashboard / Comparison / Detail / Override
# ---------------------------------------------------------------------------
class CandidateListItem(BaseModel):
    session_id: UUID
    candidate_id: UUID
    candidate_name: str
    candidate_email: str
    applied_role: str
    interview_id: UUID
    interview_title: str
    status: str
    recommendation: str | None
    overall_score: float | None
    dimension_scores: dict[str, float]
    answered_count: int
    total_questions: int
    has_manual_review: bool
    report_ready: bool
    created_at: datetime
    completed_at: datetime | None


class EvaluationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    rubric_id: UUID | None
    rubric_version: int
    provider: str
    model_name: str
    prompt_version: str
    criterion_scores: list[dict[str, Any]]
    normalized_score: float | None
    summary: str
    strengths: list[str]
    gaps: list[str]
    evidence_quotes: list[str]
    prompt_injection_detected: bool
    validation_status: str
    validation_attempts: int
    latency_ms: int | None
    raw_failure_reason: str | None
    override_by: str | None
    override_reason: str | None
    created_at: datetime


class ResponseDetailOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    question_id: UUID
    question_prompt: str
    question_type: str
    status: str
    duration_sec: float | None
    audio_deleted_at: datetime | None
    transcript_text: str | None
    transcript_segments: list[dict[str, Any]]
    whisper_model: str | None
    detected_language: str | None
    nlp_keywords: list[str]
    nlp_entities: list[dict[str, Any]]
    sentiment_json: dict[str, Any]
    confidence_json: dict[str, Any]
    error_code: str | None
    transcription_latency_ms: int | None
    evaluation: EvaluationOut | None


class SessionDetailOut(BaseModel):
    session_id: UUID
    status: str
    recommendation: str | None
    overall_score: float | None
    dimension_scores: dict[str, float]
    human_override_note: str | None
    human_override_by: str | None
    candidate: dict[str, Any]
    interview: dict[str, Any]
    responses: list[ResponseDetailOut]
    pipeline_events: list[PipelineEventOut]
    report: dict[str, Any] | None
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime


class OverrideEvaluationRequest(BaseModel):
    normalized_score: float = Field(ge=0.0, le=100.0)
    reason: str = Field(min_length=5, max_length=1000)
    recommendation: Literal["proceed", "hold", "reject"] | None = None

    @field_validator("reason")
    @classmethod
    def strip_reason(cls, v: str) -> str:
        return v.strip()
