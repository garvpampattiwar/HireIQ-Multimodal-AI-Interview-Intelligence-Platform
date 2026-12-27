import json
import logging
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from pydantic import ValidationError

from app.core.config import get_settings
from app.schemas.schemas import LLMEvaluationOutput
from app.services.recommendation import compute_normalized_score
from app.services.rubric_service import render_criteria_for_prompt

logger = logging.getLogger(__name__)

_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE | re.DOTALL)


def _strip_markdown_fences(raw_text: str) -> str:
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = _FENCE_RE.sub("", cleaned).strip()
    # Fallback: extract outermost JSON object if provider added preamble text
    if not cleaned.startswith("{"):
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start != -1 and end != -1 and end > start:
            cleaned = cleaned[start : end + 1]
    return cleaned


def load_prompt_templates() -> tuple[str, str]:
    settings = get_settings()
    prompts_dir = Path(settings.prompts_dir)
    sys_prompt = (prompts_dir / "evaluation_system.txt").read_text(encoding="utf-8")
    user_prompt = (prompts_dir / "evaluation_user.txt").read_text(encoding="utf-8")
    return sys_prompt, user_prompt


def build_evaluation_prompts(
    *,
    question_text: str,
    question_type: str,
    transcript_text: str,
    rubric_name: str,
    rubric_slug: str,
    rubric_version: int,
    rubric_criteria: list[dict[str, Any]],
) -> tuple[str, str]:
    """
    Build system & user prompts strictly excluding sentiment/confidence signals
    and wrapping transcript strictly inside untrusted data tags.
    """
    sys_tpl, user_tpl = load_prompt_templates()
    # Prevent closing tag breakout inside untrusted transcript data
    sanitized_transcript = transcript_text.replace(
        "</candidate_transcript>", "[/candidate_transcript]"
    )
    criteria_block = render_criteria_for_prompt(rubric_criteria)
    user_prompt = (
        user_tpl.replace("{{question_type}}", question_type)
        .replace("{{question_text}}", question_text)
        .replace("{{rubric_name}}", rubric_name)
        .replace("{{rubric_slug}}", rubric_slug)
        .replace("{{rubric_version}}", str(rubric_version))
        .replace("{{rubric_criteria_block}}", criteria_block)
        .replace("{{transcript_text}}", sanitized_transcript)
    )
    return sys_tpl, user_prompt


@dataclass
class EvaluationResult:
    provider: str
    model_name: str
    prompt_version: str
    validation_status: str  # "valid" | "manual_review"
    validation_attempts: int
    latency_ms: int
    normalized_score: float | None
    criterion_scores: list[dict[str, Any]]
    summary: str
    strengths: list[str]
    gaps: list[str]
    evidence_quotes: list[str]
    prompt_injection_detected: bool
    raw_failure_reason: str | None = None


def _call_gemini(system_prompt: str, user_prompt: str, model_name: str) -> str:
    settings = get_settings()
    if not settings.gemini_api_key:
        raise RuntimeError("GEMINI_API_KEY is not configured on the server")
    from google import genai  # type: ignore
    from google.genai import types  # type: ignore

    client = genai.Client(api_key=settings.gemini_api_key)
    response = client.models.generate_content(
        model=model_name,
        contents=user_prompt,
        config=types.GenerateContentConfig(
            system_instruction=system_prompt,
            temperature=settings.llm_temperature,
            response_mime_type="application/json",
        ),
    )
    return response.text or ""


def _call_openai(system_prompt: str, user_prompt: str, model_name: str) -> str:
    settings = get_settings()
    if not settings.openai_api_key:
        raise RuntimeError("OPENAI_API_KEY is not configured on the server")
    from openai import OpenAI

    client = OpenAI(api_key=settings.openai_api_key, timeout=settings.llm_timeout_seconds)
    kwargs: dict[str, Any] = {
        "model": model_name,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "response_format": {"type": "json_object"},
    }
    # Reasoning mini models may restrict temperature; only send for non-reasoning or 0.0 safely
    if not model_name.startswith("o"):
        kwargs["temperature"] = settings.llm_temperature
    resp = client.chat.completions.create(**kwargs)
    return resp.choices[0].message.content or ""


def evaluate_answer(
    *,
    question_text: str,
    question_type: str,
    transcript_text: str,
    rubric_name: str,
    rubric_slug: str,
    rubric_version: int,
    rubric_criteria: list[dict[str, Any]],
    llm_callable: Callable[[str, str, str], str] | None = None,
    provider_override: str | None = None,
    model_override: str | None = None,
    max_retries: int | None = None,
) -> EvaluationResult:
    """
    Evaluate a transcript strictly against the YAML rubric.
    Validates JSON via Pydantic; retries on invalid output, then returns
    validation_status='manual_review' with normalized_score=None (never invents a score).
    """
    settings = get_settings()
    provider = (provider_override or settings.llm_provider).lower()
    if model_override:
        model_name = model_override
    elif provider == "openai":
        model_name = settings.openai_model
    else:
        model_name = settings.gemini_model

    retries = settings.llm_max_retries if max_retries is None else max_retries
    total_attempts = max(1, retries + 1)

    if llm_callable is None:
        caller = _call_openai if provider == "openai" else _call_gemini
    else:
        caller = llm_callable

    system_prompt, base_user_prompt = build_evaluation_prompts(
        question_text=question_text,
        question_type=question_type,
        transcript_text=transcript_text,
        rubric_name=rubric_name,
        rubric_slug=rubric_slug,
        rubric_version=rubric_version,
        rubric_criteria=rubric_criteria,
    )

    expected_keys = [c["key"] for c in rubric_criteria]
    criterion_name_map = {c["key"]: c["name"] for c in rubric_criteria}
    criterion_weight_map = {c["key"]: float(c["weight"]) for c in rubric_criteria}

    started = time.perf_counter()
    last_error = "unknown_error"
    current_user_prompt = base_user_prompt

    for attempt in range(1, total_attempts + 1):
        try:
            raw_output = caller(system_prompt, current_user_prompt, model_name)
            cleaned = _strip_markdown_fences(raw_output)
            parsed_json = json.loads(cleaned)
            validated = LLMEvaluationOutput.model_validate(parsed_json)
            validated.validate_against_rubric(expected_keys)

            enriched_scores = [
                {
                    "criterion_key": cs.criterion_key,
                    "criterion_name": criterion_name_map.get(cs.criterion_key, cs.criterion_key),
                    "weight": criterion_weight_map.get(cs.criterion_key, 0.0),
                    "score": round(float(cs.score), 2),
                    "rationale": cs.rationale,
                    "evidence": cs.evidence,
                }
                for cs in validated.criterion_scores
            ]
            normalized = compute_normalized_score(enriched_scores, rubric_criteria)
            latency_ms = int((time.perf_counter() - started) * 1000)

            logger.info(
                "LLM evaluation validated provider=%s model=%s attempt=%d latency_ms=%d",
                provider,
                model_name,
                attempt,
                latency_ms,
            )
            return EvaluationResult(
                provider=provider,
                model_name=model_name,
                prompt_version=settings.prompt_version,
                validation_status="valid",
                validation_attempts=attempt,
                latency_ms=latency_ms,
                normalized_score=normalized,
                criterion_scores=enriched_scores,
                summary=validated.summary,
                strengths=validated.strengths,
                gaps=validated.gaps,
                evidence_quotes=validated.evidence_quotes,
                prompt_injection_detected=validated.prompt_injection_detected,
                raw_failure_reason=None,
            )
        except (json.JSONDecodeError, ValidationError, ValueError, RuntimeError) as exc:
            # Never log raw candidate transcripts or provider prompt echoes.
            last_error = f"{type(exc).__name__}: {str(exc)[:240]}"
            logger.warning(
                "LLM evaluation attempt=%d/%d failed provider=%s reason=%s",
                attempt,
                total_attempts,
                provider,
                type(exc).__name__,
            )
            current_user_prompt = (
                f"{base_user_prompt}\n\n"
                f"PREVIOUS_VALIDATION_ERROR: {type(exc).__name__}. "
                f"Return STRICT valid JSON only with exact criterion keys: {expected_keys}."
            )

    latency_ms = int((time.perf_counter() - started) * 1000)
    return EvaluationResult(
        provider=provider,
        model_name=model_name,
        prompt_version=settings.prompt_version,
        validation_status="manual_review",
        validation_attempts=total_attempts,
        latency_ms=latency_ms,
        normalized_score=None,  # NEVER invent a score
        criterion_scores=[],
        summary="Automated evaluation could not be validated against the rubric schema. Flagged for manual human review.",
        strengths=[],
        gaps=[],
        evidence_quotes=[],
        prompt_injection_detected=False,
        raw_failure_reason=last_error,
    )
