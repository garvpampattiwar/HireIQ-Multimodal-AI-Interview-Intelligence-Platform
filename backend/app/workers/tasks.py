import logging
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.models.models import (
    Evaluation,
    InterviewSession,
    PipelineEvent,
    Question,
    Report,
    Response,
    Rubric,
)
from app.services.audio_processor import normalize_and_chunk_audio
from app.services.audio_store import TempAudioStore
from app.services.llm_evaluator import evaluate_answer
from app.services.nlp_analyzer import analyze_transcript
from app.services.recommendation import compute_session_summary
from app.services.report_generator import generate_candidate_pdf
from app.services.rubric_service import sync_rubrics_from_disk
from app.services.transcriber import transcribe_chunks
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


def record_pipeline_event(
    db: Session,
    *,
    session_id: UUID,
    stage: str,
    status: str,
    response_id: UUID | None = None,
    celery_task_id: str | None = None,
    duration_ms: int | None = None,
    message: str = "",
) -> PipelineEvent:
    """Persist safe task execution state (zero transcript content allowed)."""
    event = PipelineEvent(
        session_id=session_id,
        response_id=response_id,
        stage=stage,
        status=status,
        celery_task_id=celery_task_id,
        duration_ms=duration_ms,
        message=message[:300],
    )
    db.add(event)
    db.commit()
    return event


def _resolve_rubric_for_question(db: Session, question: Question, session_obj: InterviewSession) -> Rubric:
    rubric = None
    if question.rubric_id:
        rubric = db.get(Rubric, question.rubric_id)
    if rubric is None and session_obj.interview and session_obj.interview.rubric_id:
        rubric = db.get(Rubric, session_obj.interview.rubric_id)
    if rubric is None:
        rubric = (
            db.query(Rubric)
            .filter(Rubric.question_type == question.question_type, Rubric.is_active.is_(True))
            .order_by(Rubric.version.desc())
            .first()
        )
    if rubric is None:
        sync_rubrics_from_disk(db)
        rubric = db.query(Rubric).filter(Rubric.is_active.is_(True)).order_by(Rubric.version.desc()).first()
    if rubric is None:
        raise RuntimeError("No active YAML rubric available for evaluation")
    return rubric


def refresh_session_rollup(db: Session, session_id: UUID) -> InterviewSession:
    """Recompute content-only overall_score, dimension_scores, and Proceed/Hold/Reject."""
    settings = get_settings()
    sess = db.get(InterviewSession, session_id)
    if sess is None:
        raise RuntimeError("Session not found")

    responses = db.query(Response).filter(Response.session_id == session_id).all()
    eval_dicts: list[dict[str, Any]] = []
    for resp in responses:
        if resp.evaluation is not None:
            eval_dicts.append(
                {
                    "validation_status": resp.evaluation.validation_status,
                    "normalized_score": resp.evaluation.normalized_score,
                    "criterion_scores": resp.evaluation.criterion_scores,
                }
            )
        elif resp.status in {"manual_review", "failed"}:
            eval_dicts.append({"validation_status": "manual_review", "normalized_score": None, "criterion_scores": []})

    if eval_dicts:
        overall, dims, rec = compute_session_summary(
            eval_dicts,
            proceed_threshold=settings.threshold_proceed,
            hold_threshold=settings.threshold_hold,
        )
        sess.overall_score = overall
        sess.dimension_scores = dims
        if sess.human_override_note is None:
            sess.recommendation = rec
        if rec == "manual_review" and sess.completed_at is not None:
            sess.status = "manual_review"
    db.commit()
    db.refresh(sess)
    return sess


def execute_report_generation(db: Session, session_id: UUID, task_id: str | None = None) -> Report:
    started = time.perf_counter()
    sess = db.get(InterviewSession, session_id)
    if sess is None:
        raise RuntimeError("Session not found")

    record_pipeline_event(
        db,
        session_id=session_id,
        stage="REPORT",
        status="running",
        celery_task_id=task_id,
        message="Generating ReportLab PDF evaluation report",
    )

    sess = refresh_session_rollup(db, session_id)
    responses = (
        db.query(Response)
        .filter(Response.session_id == session_id)
        .join(Question, Response.question_id == Question.id)
        .order_by(Question.order_index.asc())
        .all()
    )

    responses_data: list[dict[str, Any]] = []
    for r in responses:
        ev = r.evaluation
        responses_data.append(
            {
                "question_prompt": r.question.prompt_text,
                "question_type": r.question.question_type,
                "status": r.status,
                "transcript_text": r.transcript_text,
                "nlp_keywords": r.nlp_keywords,
                "sentiment_json": r.sentiment_json,
                "confidence_json": r.confidence_json,
                "evaluation": (
                    {
                        "validation_status": ev.validation_status,
                        "normalized_score": ev.normalized_score,
                        "criterion_scores": ev.criterion_scores,
                        "summary": ev.summary,
                    }
                    if ev is not None
                    else None
                ),
            }
        )

    rec = sess.recommendation or "manual_review"
    pdf_path, size_bytes, checksum = generate_candidate_pdf(
        session_id=str(sess.id),
        candidate_name=sess.candidate.full_name,
        candidate_email=sess.candidate.email,
        applied_role=sess.candidate.applied_role,
        interview_title=sess.interview.title,
        overall_score=sess.overall_score,
        recommendation=rec,
        dimension_scores=sess.dimension_scores or {},
        responses_data=responses_data,
    )

    existing = db.query(Report).filter(Report.session_id == session_id).first()
    if existing:
        existing.file_path = str(pdf_path)
        existing.file_size_bytes = size_bytes
        existing.sha256_checksum = checksum
        existing.recommendation = rec
        existing.version += 1
        existing.generated_at = datetime.now(timezone.utc)
        report = existing
    else:
        report = Report(
            session_id=session_id,
            file_path=str(pdf_path),
            file_size_bytes=size_bytes,
            sha256_checksum=checksum,
            recommendation=rec,
            version=1,
        )
        db.add(report)

    if sess.completed_at is not None and sess.status != "manual_review":
        sess.status = "completed"
    db.commit()
    db.refresh(report)

    record_pipeline_event(
        db,
        session_id=session_id,
        stage="REPORT",
        status="succeeded",
        celery_task_id=task_id,
        duration_ms=int((time.perf_counter() - started) * 1000),
        message=f"PDF report ready ({size_bytes} bytes, v{report.version})",
    )
    return report


def execute_answer_pipeline(
    *,
    response_id: str,
    audio_key: str,
    task_id: str | None = None,
    llm_callable=None,
    transcribe_callable=None,
    delete_audio_on_exit: bool = True,
) -> dict[str, Any]:
    """
    Core reusable answer pipeline:
      1. TRANSCRIBE: PyDub normalize & chunk -> Whisper w/ timestamps -> DELETE audio in finally
      2. ANALYZE: spaCy keywords/entities + VADER sentiment + confidence heuristics (info only)
      3. SCORE: LLM evaluation against YAML rubric -> Pydantic JSON validation -> retry/manual_review
      4. REPORT: If session completed & all answers finished, auto-generate PDF report
    """
    settings = get_settings()
    audio_store = TempAudioStore()
    temp_paths_to_clean: list[Path] = []
    input_path = audio_store.resolve_path(audio_key)
    temp_paths_to_clean.append(input_path)

    db = SessionLocal()
    resp_uuid = UUID(response_id)
    try:
        resp = db.get(Response, resp_uuid)
        if resp is None:
            raise RuntimeError("Response not found")
        sess = db.get(InterviewSession, resp.session_id)
        question = db.get(Question, resp.question_id)
        if sess is None or question is None:
            raise RuntimeError("Session or question missing")

        # --- Stage 1: TRANSCRIBE ---
        t_start = time.perf_counter()
        resp.status = "transcribing"
        db.commit()
        record_pipeline_event(
            db,
            session_id=sess.id,
            response_id=resp.id,
            stage="TRANSCRIBE",
            status="running",
            celery_task_id=task_id,
            message=f"Normalizing audio and running Whisper ({settings.whisper_model})",
        )

        try:
            normalized = normalize_and_chunk_audio(input_path)
            temp_paths_to_clean.append(normalized.normalized_path)
            temp_paths_to_clean.extend(normalized.chunk_paths)
            resp.duration_sec = normalized.duration_sec

            if transcribe_callable is not None:
                tr = transcribe_callable(normalized.chunk_paths)
            else:
                tr = transcribe_chunks(normalized.chunk_paths)

            resp.transcript_text = tr.text
            resp.transcript_segments = tr.segments
            resp.whisper_model = tr.model_name
            resp.detected_language = tr.language
            resp.transcription_latency_ms = tr.latency_ms
            db.commit()
            record_pipeline_event(
                db,
                session_id=sess.id,
                response_id=resp.id,
                stage="TRANSCRIBE",
                status="succeeded",
                celery_task_id=task_id,
                duration_ms=int((time.perf_counter() - t_start) * 1000),
                message=f"Transcribed {normalized.duration_sec:.1f}s into {len(tr.segments)} segments; audio scheduled for deletion",
            )
            # Mark deleted right after successful transcription
            if delete_audio_on_exit:
                for p in temp_paths_to_clean:
                    audio_store.delete(p)
                resp.audio_deleted_at = datetime.now(timezone.utc)
                db.commit()
        except Exception as exc:
            resp.error_code = type(exc).__name__
            resp.status = "failed"
            db.commit()
            record_pipeline_event(
                db,
                session_id=sess.id,
                response_id=resp.id,
                stage="TRANSCRIBE",
                status="failed",
                celery_task_id=task_id,
                duration_ms=int((time.perf_counter() - t_start) * 1000),
                message=f"Transcription failed ({type(exc).__name__}): {str(exc)[:180]}",
            )
            if delete_audio_on_exit:
                for p in temp_paths_to_clean:
                    audio_store.delete(p)
                resp.audio_deleted_at = datetime.now(timezone.utc)
                db.commit()
            raise

        # --- Stage 2: ANALYZE (informational only) ---
        a_start = time.perf_counter()
        resp.status = "analyzing"
        db.commit()
        record_pipeline_event(
            db,
            session_id=sess.id,
            response_id=resp.id,
            stage="ANALYZE",
            status="running",
            celery_task_id=task_id,
            message="Extracting spaCy keywords/entities, VADER sentiment, and fluency heuristics",
        )
        nlp_out = analyze_transcript(
            resp.transcript_text or "",
            duration_sec=resp.duration_sec,
            segments=resp.transcript_segments,
        )
        resp.nlp_keywords = nlp_out["keywords"]
        resp.nlp_entities = nlp_out["entities"]
        resp.sentiment_json = nlp_out["sentiment"]
        resp.confidence_json = nlp_out["confidence"]
        db.commit()
        record_pipeline_event(
            db,
            session_id=sess.id,
            response_id=resp.id,
            stage="ANALYZE",
            status="succeeded",
            celery_task_id=task_id,
            duration_ms=int((time.perf_counter() - a_start) * 1000),
            message=f"NLP complete ({len(resp.nlp_keywords)} keywords; informational only)",
        )

        # --- Stage 3: SCORE (strict rubric-aligned LLM evaluation) ---
        s_start = time.perf_counter()
        resp.status = "scoring"
        db.commit()
        rubric = _resolve_rubric_for_question(db, question, sess)
        record_pipeline_event(
            db,
            session_id=sess.id,
            response_id=resp.id,
            stage="SCORE",
            status="running",
            celery_task_id=task_id,
            message=f"Evaluating content against rubric {rubric.slug}@v{rubric.version}",
        )

        ev_result = evaluate_answer(
            question_text=question.prompt_text,
            question_type=question.question_type,
            transcript_text=resp.transcript_text or "",
            rubric_name=rubric.name,
            rubric_slug=rubric.slug,
            rubric_version=rubric.version,
            rubric_criteria=rubric.criteria_json,
            llm_callable=llm_callable,
        )

        existing_ev = db.query(Evaluation).filter(Evaluation.response_id == resp.id).first()
        if existing_ev is not None:
            db.delete(existing_ev)
            db.flush()

        ev_record = Evaluation(
            response_id=resp.id,
            rubric_id=rubric.id,
            rubric_version=rubric.version,
            provider=ev_result.provider,
            model_name=ev_result.model_name,
            prompt_version=ev_result.prompt_version,
            criterion_scores=ev_result.criterion_scores,
            normalized_score=ev_result.normalized_score,
            summary=ev_result.summary,
            strengths=ev_result.strengths,
            gaps=ev_result.gaps,
            evidence_quotes=ev_result.evidence_quotes,
            prompt_injection_detected=ev_result.prompt_injection_detected,
            validation_status=ev_result.validation_status,
            validation_attempts=ev_result.validation_attempts,
            latency_ms=ev_result.latency_ms,
            raw_failure_reason=ev_result.raw_failure_reason,
        )
        db.add(ev_record)
        resp.status = "scored" if ev_result.validation_status == "valid" else "manual_review"
        db.commit()

        record_pipeline_event(
            db,
            session_id=sess.id,
            response_id=resp.id,
            stage="SCORE",
            status="succeeded" if ev_result.validation_status == "valid" else "manual_review",
            celery_task_id=task_id,
            duration_ms=int((time.perf_counter() - s_start) * 1000),
            message=(
                f"Validated rubric score ({ev_result.model_name}, attempts={ev_result.validation_attempts})"
                if ev_result.validation_status == "valid"
                else "Flagged for manual review after invalid LLM JSON"
            ),
        )

        refresh_session_rollup(db, sess.id)

        # Auto-generate report if candidate already finished and no responses are still pending
        pending_count = (
            db.query(Response)
            .filter(
                Response.session_id == sess.id,
                Response.status.in_(["uploaded", "transcribing", "analyzing", "scoring"]),
            )
            .count()
        )
        if sess.completed_at is not None and pending_count == 0:
            execute_report_generation(db, sess.id, task_id=task_id)

        return {"response_id": str(resp.id), "status": resp.status, "audio_deleted": resp.audio_deleted_at is not None}

    finally:
        if delete_audio_on_exit:
            for p in temp_paths_to_clean:
                audio_store.delete(p)
        db.close()


def execute_re_evaluate_response(response_id: str, task_id: str | None = None, llm_callable=None) -> dict[str, Any]:
    """Re-run LLM evaluation only (when transcript is already stored and audio deleted)."""
    db = SessionLocal()
    try:
        resp = db.get(Response, UUID(response_id))
        if resp is None or not resp.transcript_text:
            raise RuntimeError("Response transcript unavailable for re-evaluation")
        sess = db.get(InterviewSession, resp.session_id)
        question = db.get(Question, resp.question_id)
        rubric = _resolve_rubric_for_question(db, question, sess)  # type: ignore[arg-type]

        record_pipeline_event(
            db,
            session_id=sess.id,  # type: ignore[union-attr]
            response_id=resp.id,
            stage="SCORE",
            status="running",
            celery_task_id=task_id,
            message=f"Retrying LLM rubric evaluation ({rubric.slug}@v{rubric.version})",
        )
        ev_result = evaluate_answer(
            question_text=question.prompt_text,  # type: ignore[union-attr]
            question_type=question.question_type,  # type: ignore[union-attr]
            transcript_text=resp.transcript_text,
            rubric_name=rubric.name,
            rubric_slug=rubric.slug,
            rubric_version=rubric.version,
            rubric_criteria=rubric.criteria_json,
            llm_callable=llm_callable,
        )
        existing_ev = db.query(Evaluation).filter(Evaluation.response_id == resp.id).first()
        if existing_ev:
            db.delete(existing_ev)
            db.flush()
        db.add(
            Evaluation(
                response_id=resp.id,
                rubric_id=rubric.id,
                rubric_version=rubric.version,
                provider=ev_result.provider,
                model_name=ev_result.model_name,
                prompt_version=ev_result.prompt_version,
                criterion_scores=ev_result.criterion_scores,
                normalized_score=ev_result.normalized_score,
                summary=ev_result.summary,
                strengths=ev_result.strengths,
                gaps=ev_result.gaps,
                evidence_quotes=ev_result.evidence_quotes,
                prompt_injection_detected=ev_result.prompt_injection_detected,
                validation_status=ev_result.validation_status,
                validation_attempts=ev_result.validation_attempts,
                latency_ms=ev_result.latency_ms,
                raw_failure_reason=ev_result.raw_failure_reason,
            )
        )
        resp.status = "scored" if ev_result.validation_status == "valid" else "manual_review"
        db.commit()
        refresh_session_rollup(db, sess.id)  # type: ignore[union-attr]
        record_pipeline_event(
            db,
            session_id=sess.id,  # type: ignore[union-attr]
            response_id=resp.id,
            stage="SCORE",
            status="succeeded" if ev_result.validation_status == "valid" else "manual_review",
            celery_task_id=task_id,
            message=f"Re-evaluation finished with status={ev_result.validation_status}",
        )
        return {"response_id": str(resp.id), "status": resp.status}
    finally:
        db.close()


if celery_app is not None:

    @celery_app.task(
        bind=True,
        name="hireiq.process_answer",
        max_retries=get_settings().whisper_max_retries,
        default_retry_delay=5,
    )
    def process_answer_task(self, response_id: str, audio_key: str) -> dict[str, Any]:
        max_r = get_settings().whisper_max_retries
        will_retry = self.request.retries < max_r
        try:
            # Keep temp audio until final attempt or transcription success so retries can reuse it!
            return execute_answer_pipeline(
                response_id=response_id,
                audio_key=audio_key,
                task_id=self.request.id,
                delete_audio_on_exit=(not will_retry),
            )
        except Exception as exc:
            logger.warning(
                "Answer pipeline failed response_id=%s retry=%d/%d err=%s",
                response_id,
                self.request.retries,
                max_r,
                type(exc).__name__,
            )
            db = SessionLocal()
            try:
                resp = db.get(Response, UUID(response_id))
                if resp is not None:
                    resp.error_code = type(exc).__name__
                    resp.status = "uploaded" if will_retry else "failed"
                    db.commit()
                    record_pipeline_event(
                        db,
                        session_id=resp.session_id,
                        response_id=resp.id,
                        stage="TRANSCRIBE",
                        status="retrying" if will_retry else "failed",
                        celery_task_id=self.request.id,
                        message=f"Task error ({type(exc).__name__}); retry {self.request.retries + 1}/{max_r}"
                        if will_retry
                        else f"Failed after {max_r} retries ({type(exc).__name__})",
                    )
            finally:
                db.close()
            if will_retry:
                raise self.retry(exc=exc, countdown=min(30, 5 * (2 ** self.request.retries)))
            raise

    @celery_app.task(bind=True, name="hireiq.generate_report")
    def generate_report_task(self, session_id: str) -> dict[str, Any]:
        db = SessionLocal()
        try:
            report = execute_report_generation(db, UUID(session_id), task_id=self.request.id)
            return {"report_id": str(report.id), "version": report.version}
        finally:
            db.close()

    @celery_app.task(bind=True, name="hireiq.retry_evaluation")
    def retry_evaluation_task(self, response_id: str) -> dict[str, Any]:
        return execute_re_evaluate_response(response_id, task_id=self.request.id)
else:  # pragma: no cover
    process_answer_task = None
    generate_report_task = None
    retry_evaluation_task = None
