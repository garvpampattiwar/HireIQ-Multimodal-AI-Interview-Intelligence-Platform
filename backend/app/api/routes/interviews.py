from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session, selectinload

from app.api.deps import PaginationParams, get_current_user, paginate_meta
from app.core.database import get_db
from app.models.models import Interview, Question, User
from app.schemas.schemas import (
    InterviewCreate,
    InterviewOut,
    InterviewUpdate,
    PaginatedResponse,
    QuestionCreate,
    QuestionOut,
    QuestionUpdate,
    ReorderQuestionsRequest,
)

router = APIRouter(tags=["interviews & questions"])


@router.get("/interviews", response_model=PaginatedResponse)
def list_interviews(
    active_only: bool = Query(default=False),
    pagination: PaginationParams = Depends(),
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
) -> PaginatedResponse:
    query = db.query(Interview).options(selectinload(Interview.questions))
    if active_only:
        query = query.filter(Interview.is_active.is_(True))
    total = query.count()
    rows = (
        query.order_by(Interview.created_at.desc())
        .offset(pagination.offset)
        .limit(pagination.page_size)
        .all()
    )
    meta = paginate_meta(total, pagination.page, pagination.page_size)
    return PaginatedResponse(
        items=[InterviewOut.model_validate(i).model_dump(mode="json") for i in rows], **meta
    )


@router.post("/interviews", response_model=InterviewOut, status_code=status.HTTP_201_CREATED)
def create_interview(
    payload: InterviewCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> InterviewOut:
    interview = Interview(
        title=payload.title,
        role_name=payload.role_name,
        description=payload.description,
        default_time_limit_sec=payload.default_time_limit_sec,
        rubric_id=payload.rubric_id,
        created_by=current_user.id,
    )
    db.add(interview)
    db.flush()

    for idx, q in enumerate(payload.questions):
        db.add(
            Question(
                interview_id=interview.id,
                rubric_id=q.rubric_id or payload.rubric_id,
                prompt_text=q.prompt_text,
                question_type=q.question_type,
                time_limit_sec=q.time_limit_sec,
                order_index=q.order_index if q.order_index else idx,
                is_bank_item=q.is_bank_item,
                tags_json=q.tags,
            )
        )
    db.commit()
    db.refresh(interview)
    return InterviewOut.model_validate(interview)


@router.get("/interviews/{interview_id}", response_model=InterviewOut)
def get_interview(
    interview_id: UUID,
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
) -> InterviewOut:
    interview = (
        db.query(Interview)
        .options(selectinload(Interview.questions))
        .filter(Interview.id == interview_id)
        .first()
    )
    if interview is None:
        raise HTTPException(status_code=404, detail="Interview not found")
    return InterviewOut.model_validate(interview)


@router.patch("/interviews/{interview_id}", response_model=InterviewOut)
def update_interview(
    interview_id: UUID,
    payload: InterviewUpdate,
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
) -> InterviewOut:
    interview = db.get(Interview, interview_id)
    if interview is None:
        raise HTTPException(status_code=404, detail="Interview not found")
    for field, val in payload.model_dump(exclude_unset=True).items():
        setattr(interview, field, val)
    db.commit()
    db.refresh(interview)
    return InterviewOut.model_validate(interview)


@router.delete("/interviews/{interview_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_interview(
    interview_id: UUID,
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
) -> None:
    interview = db.get(Interview, interview_id)
    if interview is None:
        raise HTTPException(status_code=404, detail="Interview not found")
    db.delete(interview)
    db.commit()


@router.post("/interviews/{interview_id}/questions/reorder")
def reorder_questions(
    interview_id: UUID,
    payload: ReorderQuestionsRequest,
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
) -> dict[str, str]:
    questions = db.query(Question).filter(Question.interview_id == interview_id).all()
    by_id = {q.id: q for q in questions}
    for idx, qid in enumerate(payload.question_ids):
        if qid in by_id:
            by_id[qid].order_index = idx
    db.commit()
    return {"status": "reordered"}


# ---------------------------------------------------------------------------
# Question Bank
# ---------------------------------------------------------------------------
@router.get("/questions", response_model=PaginatedResponse)
def list_questions(
    question_type: str | None = Query(default=None),
    interview_id: UUID | None = Query(default=None),
    is_bank_item: bool | None = Query(default=None),
    search: str | None = Query(default=None),
    pagination: PaginationParams = Depends(),
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
) -> PaginatedResponse:
    query = db.query(Question)
    if question_type:
        query = query.filter(Question.question_type == question_type)
    if interview_id:
        query = query.filter(Question.interview_id == interview_id)
    if is_bank_item is not None:
        query = query.filter(Question.is_bank_item.is_(is_bank_item))
    if search:
        query = query.filter(Question.prompt_text.ilike(f"%{search.strip()}%"))
    total = query.count()
    rows = (
        query.order_by(Question.order_index.asc(), Question.created_at.desc())
        .offset(pagination.offset)
        .limit(pagination.page_size)
        .all()
    )
    meta = paginate_meta(total, pagination.page, pagination.page_size)
    return PaginatedResponse(
        items=[QuestionOut.model_validate(q).model_dump(mode="json") for q in rows], **meta
    )


@router.post("/questions", response_model=QuestionOut, status_code=status.HTTP_201_CREATED)
def create_question(
    payload: QuestionCreate,
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
) -> QuestionOut:
    question = Question(
        interview_id=payload.interview_id,
        rubric_id=payload.rubric_id,
        prompt_text=payload.prompt_text,
        question_type=payload.question_type,
        time_limit_sec=payload.time_limit_sec,
        order_index=payload.order_index,
        is_bank_item=payload.is_bank_item,
        tags_json=payload.tags,
    )
    db.add(question)
    db.commit()
    db.refresh(question)
    return QuestionOut.model_validate(question)


@router.patch("/questions/{question_id}", response_model=QuestionOut)
def update_question(
    question_id: UUID,
    payload: QuestionUpdate,
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
) -> QuestionOut:
    question = db.get(Question, question_id)
    if question is None:
        raise HTTPException(status_code=404, detail="Question not found")
    data = payload.model_dump(exclude_unset=True)
    if "tags" in data:
        question.tags_json = data.pop("tags")
    for field, val in data.items():
        setattr(question, field, val)
    db.commit()
    db.refresh(question)
    return QuestionOut.model_validate(question)


@router.delete("/questions/{question_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_question(
    question_id: UUID,
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
) -> None:
    question = db.get(Question, question_id)
    if question is None:
        raise HTTPException(status_code=404, detail="Question not found")
    db.delete(question)
    db.commit()
