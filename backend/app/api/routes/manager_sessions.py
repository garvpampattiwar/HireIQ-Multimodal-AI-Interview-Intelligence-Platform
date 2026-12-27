from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from fastapi.responses import FileResponse
from sqlalchemy import or_
from sqlalchemy.orm import Session, selectinload

from app.api.deps import PaginationParams, get_current_user, paginate_meta
from app.core.config import get_settings
from app.core.database import SessionLocal, get_db
from app.core.security import generate_session_token, hash_session_token
from app.models.models import (
    Candidate,
    Evaluation,
    Interview,
    InterviewSession,
    PipelineEvent,
    Response,
    User,
)
from app.schemas.schemas import (
    CandidateListItem,
    EvaluationOut,
    OverrideEvaluationRequest,
    PaginatedResponse,
    PipelineEventOut,
    ResponseDetailOut,
    SessionCreatedResponse,
    SessionCreateRequest,
    SessionDetailOut,
)
from app.workers.tasks import (
    execute_re_evaluate_response,
    execute_report_generation,
    generate_report_task,
    refresh_session_rollup,
    retry_evaluation_task,
)

router = APIRouter(tags=["manager dashboard"])


@router.post("/sessions", response_model=SessionCreatedResponse, status_code=status.HTTP_201_CREATED)
def create_candidate_session(
    payload: SessionCreateRequest,
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
) -> SessionCreatedResponse:
    settings = get_settings()
    interview = db.get(Interview, payload.interview_id)
    if interview is None:
        raise HTTPException(status_code=404, detail="Interview not found")

    candidate = db.query(Candidate).filter(Candidate.email == payload.candidate_email.lower()).first()
    if candidate is None:
        candidate = Candidate(
            full_name=payload.candidate_name.strip(),
            email=payload.candidate_email.lower(),
            applied_role=payload.applied_role or interview.role_name,
            notes=payload.notes,
        )
        db.add(candidate)
        db.flush()

    raw_token = generate_session_token()
    expires_at = datetime.now(timezone.utc) + timedelta(hours=payload.expires_in_hours)
    sess = InterviewSession(
        interview_id=interview.id,
        candidate_id=candidate.id,
        access_token_hash=hash_session_token(raw_token),
        status="invited",
        expires_at=expires_at,
    )
    db.add(sess)
    db.commit()
    db.refresh(sess)

    link = f"{settings.frontend_url.rstrip('/')}/interview/{raw_token}"
    return SessionCreatedResponse(
        session_id=sess.id,
        candidate_id=candidate.id,
        interview_id=interview.id,
        interview_link=link,
        access_token=raw_token,
        expires_at=expires_at,
    )


@router.get("/candidates", response_model=PaginatedResponse)
def list_candidates(
    interview_id: UUID | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    recommendation: str | None = Query(default=None),
    min_score: float | None = Query(default=None, ge=0.0, le=100.0),
    search: str | None = Query(default=None),
    sort_by: str = Query(default="created_at", pattern=r"^(created_at|overall_score|candidate_name)$"),
    sort_dir: str = Query(default="desc", pattern=r"^(asc|desc)$"),
    pagination: PaginationParams = Depends(),
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
) -> PaginatedResponse:
    """Paginated candidate evaluations list — no unbound DB queries."""
    query = (
        db.query(InterviewSession)
        .join(Candidate, InterviewSession.candidate_id == Candidate.id)
        .join(Interview, InterviewSession.interview_id == Interview.id)
        .options(
            selectinload(InterviewSession.candidate),
            selectinload(InterviewSession.interview).selectinload(Interview.questions),
            selectinload(InterviewSession.responses).selectinload(Response.evaluation),
            selectinload(InterviewSession.report),
        )
    )
    if interview_id:
        query = query.filter(InterviewSession.interview_id == interview_id)
    if status_filter:
        query = query.filter(InterviewSession.status == status_filter)
    if recommendation:
        query = query.filter(InterviewSession.recommendation == recommendation)
    if min_score is not None:
        query = query.filter(InterviewSession.overall_score >= min_score)
    if search:
        term = f"%{search.strip()}%"
        query = query.filter(
            or_(
                Candidate.full_name.ilike(term),
                Candidate.email.ilike(term),
                Candidate.applied_role.ilike(term),
            )
        )

    total = query.count()
    sort_col = {
        "created_at": InterviewSession.created_at,
        "overall_score": InterviewSession.overall_score,
        "candidate_name": Candidate.full_name,
    }[sort_by]
    order_expr = sort_col.asc() if sort_dir == "asc" else sort_col.desc()

    rows = (
        query.order_by(order_expr)
        .offset(pagination.offset)
        .limit(pagination.page_size)
        .all()
    )

    items = [
        CandidateListItem(
            session_id=s.id,
            candidate_id=s.candidate.id,
            candidate_name=s.candidate.full_name,
            candidate_email=s.candidate.email,
            applied_role=s.candidate.applied_role,
            interview_id=s.interview.id,
            interview_title=s.interview.title,
            status=s.status,
            recommendation=s.recommendation,
            overall_score=s.overall_score,
            dimension_scores=s.dimension_scores or {},
            answered_count=len(s.responses),
            total_questions=len(s.interview.questions),
            has_manual_review=any(
                r.status == "manual_review"
                or (r.evaluation is not None and r.evaluation.validation_status == "manual_review")
                for r in s.responses
            ),
            report_ready=s.report is not None,
            created_at=s.created_at,
            completed_at=s.completed_at,
        ).model_dump(mode="json")
        for s in rows
    ]
    meta = paginate_meta(total, pagination.page, pagination.page_size)
    return PaginatedResponse(items=items, **meta)


@router.get("/candidates/compare")
def compare_candidates(
    session_ids: str = Query(..., description="Comma-separated session UUIDs (max 10)"),
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
) -> dict:
    raw_ids = [part.strip() for part in session_ids.split(",") if part.strip()]
    if not raw_ids:
        raise HTTPException(status_code=400, detail="Provide at least one session_id")
    if len(raw_ids) > 10:
        raise HTTPException(status_code=400, detail="Maximum 10 candidates per comparison")
    try:
        uuids = [UUID(i) for i in raw_ids]
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid UUID in session_ids")

    sessions = (
        db.query(InterviewSession)
        .options(
            selectinload(InterviewSession.candidate),
            selectinload(InterviewSession.interview),
            selectinload(InterviewSession.responses),
        )
        .filter(InterviewSession.id.in_(uuids))
        .all()
    )
    all_dimensions: set[str] = set()
    compared = []
    for s in sessions:
        dims = s.dimension_scores or {}
        all_dimensions.update(dims.keys())
        compared.append(
            {
                "session_id": str(s.id),
                "candidate_name": s.candidate.full_name,
                "applied_role": s.candidate.applied_role,
                "interview_title": s.interview.title,
                "status": s.status,
                "recommendation": s.recommendation,
                "overall_score": s.overall_score,
                "dimension_scores": dims,
                "answered_count": len(s.responses),
                "completed_at": s.completed_at.isoformat() if s.completed_at else None,
            }
        )
    return {"dimensions": sorted(all_dimensions), "candidates": compared}


@router.get("/sessions/{session_id}", response_model=SessionDetailOut)
def get_session_detail(
    session_id: UUID,
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
) -> SessionDetailOut:
    sess = (
        db.query(InterviewSession)
        .options(
            selectinload(InterviewSession.candidate),
            selectinload(InterviewSession.interview),
            selectinload(InterviewSession.responses).selectinload(Response.question),
            selectinload(InterviewSession.responses).selectinload(Response.evaluation),
            selectinload(InterviewSession.report),
        )
        .filter(InterviewSession.id == session_id)
        .first()
    )
    if sess is None:
        raise HTTPException(status_code=404, detail="Session not found")

    events = (
        db.query(PipelineEvent)
        .filter(PipelineEvent.session_id == sess.id)
        .order_by(PipelineEvent.created_at.asc(), PipelineEvent.id.asc())
        .all()
    )

    resp_out = []
    for r in sorted(sess.responses, key=lambda x: x.question.order_index):
        ev_out = EvaluationOut.model_validate(r.evaluation) if r.evaluation else None
        resp_out.append(
            ResponseDetailOut(
                id=r.id,
                question_id=r.question_id,
                question_prompt=r.question.prompt_text,
                question_type=r.question.question_type,
                status=r.status,
                duration_sec=r.duration_sec,
                audio_deleted_at=r.audio_deleted_at,
                transcript_text=r.transcript_text,
                transcript_segments=r.transcript_segments or [],
                whisper_model=r.whisper_model,
                detected_language=r.detected_language,
                nlp_keywords=r.nlp_keywords or [],
                nlp_entities=r.nlp_entities or [],
                sentiment_json=r.sentiment_json or {},
                confidence_json=r.confidence_json or {},
                error_code=r.error_code,
                transcription_latency_ms=r.transcription_latency_ms,
                evaluation=ev_out,
            )
        )

    return SessionDetailOut(
        session_id=sess.id,
        status=sess.status,
        recommendation=sess.recommendation,
        overall_score=sess.overall_score,
        dimension_scores=sess.dimension_scores or {},
        human_override_note=sess.human_override_note,
        human_override_by=sess.human_override_by,
        candidate={
            "id": str(sess.candidate.id),
            "full_name": sess.candidate.full_name,
            "email": sess.candidate.email,
            "applied_role": sess.candidate.applied_role,
            "notes": sess.candidate.notes,
        },
        interview={
            "id": str(sess.interview.id),
            "title": sess.interview.title,
            "role_name": sess.interview.role_name,
        },
        responses=resp_out,
        pipeline_events=[PipelineEventOut.model_validate(e) for e in events],
        report=(
            {
                "id": str(sess.report.id),
                "version": sess.report.version,
                "file_size_bytes": sess.report.file_size_bytes,
                "generated_at": sess.report.generated_at.isoformat(),
                "recommendation": sess.report.recommendation,
            }
            if sess.report
            else None
        ),
        started_at=sess.started_at,
        completed_at=sess.completed_at,
        created_at=sess.created_at,
    )


@router.post("/sessions/{session_id}/responses/{response_id}/override")
def override_evaluation(
    session_id: UUID,
    response_id: UUID,
    payload: OverrideEvaluationRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    resp = (
        db.query(Response)
        .filter(Response.id == response_id, Response.session_id == session_id)
        .first()
    )
    if resp is None:
        raise HTTPException(status_code=404, detail="Response not found")

    ev = resp.evaluation
    if ev is None:
        ev = Evaluation(
            response_id=resp.id,
            rubric_version=1,
            provider="human",
            model_name="human_reviewer",
            prompt_version="manual",
            criterion_scores=[],
            normalized_score=payload.normalized_score,
            summary="Manually scored by hiring manager.",
            validation_status="valid",
            validation_attempts=0,
            override_by=current_user.email,
            override_reason=payload.reason,
        )
        db.add(ev)
    else:
        ev.normalized_score = payload.normalized_score
        ev.validation_status = "valid"
        ev.override_by = current_user.email
        ev.override_reason = payload.reason

    resp.status = "scored"
    sess = db.get(InterviewSession, session_id)
    if sess and payload.recommendation:
        sess.recommendation = payload.recommendation
        sess.human_override_note = payload.reason
        sess.human_override_by = current_user.email
    db.commit()
    sess = refresh_session_rollup(db, session_id)
    return {
        "response_id": str(resp.id),
        "normalized_score": payload.normalized_score,
        "session_recommendation": sess.recommendation,
        "overall_score": sess.overall_score,
    }


@router.post("/sessions/{session_id}/responses/{response_id}/retry", status_code=status.HTTP_202_ACCEPTED)
def retry_response_evaluation(
    session_id: UUID,
    response_id: UUID,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
) -> dict:
    settings = get_settings()
    resp = (
        db.query(Response)
        .filter(Response.id == response_id, Response.session_id == session_id)
        .first()
    )
    if resp is None:
        raise HTTPException(status_code=404, detail="Response not found")
    if not resp.transcript_text:
        raise HTTPException(
            status_code=409,
            detail="Transcript missing and raw audio is deleted; candidate must re-record.",
        )

    if retry_evaluation_task is not None and not settings.celery_task_always_eager:
        try:
            task = retry_evaluation_task.delay(str(resp.id))
            return {"status": "queued", "task_id": task.id}
        except Exception:
            if settings.is_production:
                raise HTTPException(status_code=503, detail="Task queue unavailable")
    background_tasks.add_task(execute_re_evaluate_response, str(resp.id))
    return {"status": "queued", "task_id": "local-bg"}


@router.post("/sessions/{session_id}/report/generate", status_code=status.HTTP_202_ACCEPTED)
def trigger_report_generation(
    session_id: UUID,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
) -> dict:
    settings = get_settings()
    sess = db.get(InterviewSession, session_id)
    if sess is None:
        raise HTTPException(status_code=404, detail="Session not found")

    if generate_report_task is not None and not settings.celery_task_always_eager:
        try:
            task = generate_report_task.delay(str(session_id))
            return {"status": "queued", "task_id": task.id}
        except Exception:
            if settings.is_production:
                raise HTTPException(status_code=503, detail="Task queue unavailable")

    def _run_report(sid: UUID) -> None:
        bg_db = SessionLocal()
        try:
            execute_report_generation(bg_db, sid)
        finally:
            bg_db.close()

    background_tasks.add_task(_run_report, session_id)
    return {"status": "queued", "task_id": "local-bg"}


@router.get("/sessions/{session_id}/report")
def download_report(
    session_id: UUID,
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
) -> FileResponse:
    sess = (
        db.query(InterviewSession)
        .options(selectinload(InterviewSession.report), selectinload(InterviewSession.candidate))
        .filter(InterviewSession.id == session_id)
        .first()
    )
    if sess is None:
        raise HTTPException(status_code=404, detail="Session not found")
    if sess.report is None or not Path(sess.report.file_path).exists():
        # Generate on-demand only if missing? Keep PDF generation pure ReportLab (fast <100ms, no AI)
        execute_report_generation(db, session_id)
        db.refresh(sess)
    if sess.report is None or not Path(sess.report.file_path).exists():
        raise HTTPException(status_code=404, detail="Report not yet available")

    safe_name = sess.candidate.full_name.lower().replace(" ", "_")
    return FileResponse(
        path=sess.report.file_path,
        media_type="application/pdf",
        filename=f"hireiq_{safe_name}_{str(session_id)[:8]}.pdf",
    )
