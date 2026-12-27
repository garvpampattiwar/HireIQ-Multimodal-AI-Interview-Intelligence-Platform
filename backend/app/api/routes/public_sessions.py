import uuid
from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session, selectinload

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import hash_session_token
from app.models.models import Interview, InterviewSession, PipelineEvent, Question, Response
from app.schemas.schemas import (
    PipelineEventOut,
    PublicQuestionOut,
    PublicSessionOut,
    PublicSessionStatusOut,
    UploadAnswerAccepted,
)
from app.services.audio_store import TempAudioStore
from app.workers.tasks import (
    execute_answer_pipeline,
    execute_report_generation,
    generate_report_task,
    process_answer_task,
    record_pipeline_event,
)

router = APIRouter(prefix="/public/sessions", tags=["candidate session"])


def _load_valid_session(token: str, db: Session) -> InterviewSession:
    token_hash = hash_session_token(token)
    sess = (
        db.query(InterviewSession)
        .options(
            selectinload(InterviewSession.interview).selectinload(Interview.questions),
            selectinload(InterviewSession.candidate),
            selectinload(InterviewSession.responses),
            selectinload(InterviewSession.report),
        )
        .filter(InterviewSession.access_token_hash == token_hash)
        .first()
    )
    if sess is None:
        raise HTTPException(status_code=404, detail="Invalid interview link")
    if sess.expires_at is not None:
        exp = sess.expires_at
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=timezone.utc)
        if exp < datetime.now(timezone.utc):
            sess.status = "expired"
            db.commit()
            raise HTTPException(status_code=410, detail="This interview link has expired")
    return sess


@router.get("/{token}", response_model=PublicSessionOut)
def get_public_session(token: str, db: Session = Depends(get_db)) -> PublicSessionOut:
    sess = _load_valid_session(token, db)
    resp_by_q = {r.question_id: r for r in sess.responses}
    questions = [
        PublicQuestionOut(
            id=q.id,
            prompt_text=q.prompt_text,
            question_type=q.question_type,
            time_limit_sec=q.time_limit_sec,
            order_index=q.order_index,
            submitted=q.id in resp_by_q,
            response_status=resp_by_q[q.id].status if q.id in resp_by_q else None,
        )
        for q in sorted(sess.interview.questions, key=lambda item: item.order_index)
    ]
    return PublicSessionOut(
        session_id=sess.id,
        interview_title=sess.interview.title,
        role_name=sess.interview.role_name,
        candidate_name=sess.candidate.full_name,
        status=sess.status,
        questions=questions,
        started_at=sess.started_at,
        completed_at=sess.completed_at,
        expires_at=sess.expires_at,
    )


@router.post("/{token}/start")
def start_public_session(token: str, db: Session = Depends(get_db)) -> dict:
    sess = _load_valid_session(token, db)
    if sess.started_at is None:
        sess.started_at = datetime.now(timezone.utc)
    if sess.status == "invited":
        sess.status = "in_progress"
    db.commit()
    return {"session_id": str(sess.id), "status": sess.status, "started_at": sess.started_at}


async def _extract_audio_bytes(request: Request) -> tuple[bytes, str]:
    content_type = request.headers.get("content-type", "")
    if "multipart/form-data" in content_type.lower():
        form = await request.form()
        upload = form.get("file") or form.get("audio")
        if upload is None or not hasattr(upload, "read"):
            raise HTTPException(status_code=400, detail="Missing audio file field ('file' or 'audio')")
        data = await upload.read()  # type: ignore[union-attr]
        filename = getattr(upload, "filename", "answer.webm") or "answer.webm"
        return data, filename
    data = await request.body()
    ext_map = {
        "audio/wav": "answer.wav",
        "audio/x-wav": "answer.wav",
        "audio/ogg": "answer.ogg",
        "audio/mp4": "answer.m4a",
        "audio/mpeg": "answer.mp3",
    }
    filename = ext_map.get(content_type.split(";")[0].strip().lower(), "answer.webm")
    return data, filename


@router.post(
    "/{token}/answers/{question_id}",
    response_model=UploadAnswerAccepted,
    status_code=status.HTTP_202_ACCEPTED,
)
async def upload_answer_audio(
    token: str,
    question_id: UUID,
    request: Request,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
) -> UploadAnswerAccepted:
    """
    Accepts candidate audio blob, writes temporarily, records UPLOAD stage,
    enqueues async Celery transcription+NLP+LLM task immediately, and returns 202.
    NEVER blocks HTTP response on transcription or LLM evaluation.
    """
    settings = get_settings()
    sess = _load_valid_session(token, db)
    question = (
        db.query(Question)
        .filter(Question.id == question_id, Question.interview_id == sess.interview_id)
        .first()
    )
    if question is None:
        raise HTTPException(status_code=404, detail="Question not found for this interview")

    audio_bytes, filename = await _extract_audio_bytes(request)
    if not audio_bytes:
        raise HTTPException(status_code=400, detail="Uploaded audio file is empty")
    if len(audio_bytes) > settings.max_upload_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"Audio file exceeds max size ({settings.max_upload_mb} MB)",
        )

    store = TempAudioStore()
    audio_key = store.save_bytes(audio_bytes, original_filename=filename)

    existing = (
        db.query(Response)
        .filter(Response.session_id == sess.id, Response.question_id == question.id)
        .first()
    )
    if existing:
        existing.status = "uploaded"
        existing.error_code = None
        resp = existing
    else:
        resp = Response(session_id=sess.id, question_id=question.id, status="uploaded")
        db.add(resp)

    if sess.started_at is None:
        sess.started_at = datetime.now(timezone.utc)
    if sess.status == "invited":
        sess.status = "in_progress"
    db.commit()
    db.refresh(resp)

    task_id = f"bg-{uuid.uuid4().hex[:12]}"
    if process_answer_task is not None and not settings.celery_task_always_eager:
        try:
            async_result = process_answer_task.delay(str(resp.id), audio_key)
            task_id = async_result.id
        except Exception:
            # Fallback only when Redis broker is down in non-production dev
            if settings.is_production:
                store.delete(audio_key)
                raise HTTPException(status_code=503, detail="Task queue unavailable")
            background_tasks.add_task(
                execute_answer_pipeline,
                response_id=str(resp.id),
                audio_key=audio_key,
                task_id=task_id,
            )
    else:
        background_tasks.add_task(
            execute_answer_pipeline,
            response_id=str(resp.id),
            audio_key=audio_key,
            task_id=task_id,
        )

    record_pipeline_event(
        db,
        session_id=sess.id,
        response_id=resp.id,
        stage="UPLOAD",
        status="succeeded",
        celery_task_id=task_id,
        message=f"Received {len(audio_bytes)} bytes; queued for async transcription",
    )
    return UploadAnswerAccepted(response_id=resp.id, question_id=question.id, task_id=task_id)


@router.post("/{token}/complete", status_code=status.HTTP_202_ACCEPTED)
def complete_public_session(
    token: str,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
) -> dict:
    settings = get_settings()
    sess = _load_valid_session(token, db)
    if sess.completed_at is None:
        sess.completed_at = datetime.now(timezone.utc)
    sess.status = "processing"
    db.commit()

    pending = (
        db.query(Response)
        .filter(
            Response.session_id == sess.id,
            Response.status.in_(["uploaded", "transcribing", "analyzing", "scoring"]),
        )
        .count()
    )
    if pending == 0:
        if generate_report_task is not None and not settings.celery_task_always_eager:
            try:
                generate_report_task.delay(str(sess.id))
            except Exception:
                background_tasks.add_task(execute_report_generation, db, sess.id)
        else:
            def _gen_report_bg(sid: UUID) -> None:
                from app.core.database import SessionLocal
                bg_db = SessionLocal()
                try:
                    execute_report_generation(bg_db, sid)
                finally:
                    bg_db.close()
            background_tasks.add_task(_gen_report_bg, sess.id)

    return {"session_id": str(sess.id), "status": sess.status, "pending_answers": pending}


@router.get("/{token}/status", response_model=PublicSessionStatusOut)
def get_public_session_status(token: str, db: Session = Depends(get_db)) -> PublicSessionStatusOut:
    sess = _load_valid_session(token, db)
    events = (
        db.query(PipelineEvent)
        .filter(PipelineEvent.session_id == sess.id)
        .order_by(PipelineEvent.created_at.asc(), PipelineEvent.id.asc())
        .all()
    )
    responses_summary = [
        {
            "response_id": str(r.id),
            "question_id": str(r.question_id),
            "status": r.status,
            "audio_deleted": r.audio_deleted_at is not None,
        }
        for r in sess.responses
    ]
    return PublicSessionStatusOut(
        session_id=sess.id,
        status=sess.status,
        responses=responses_summary,
        pipeline_events=[PipelineEventOut.model_validate(e) for e in events],
        report_ready=sess.report is not None,
    )
