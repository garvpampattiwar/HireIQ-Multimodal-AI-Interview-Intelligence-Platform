from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import PaginationParams, get_current_user, paginate_meta
from app.core.database import get_db
from app.models.models import Rubric, User
from app.schemas.schemas import (
    PaginatedResponse,
    RubricCreateRequest,
    RubricOut,
    RubricValidateRequest,
)
from app.services.rubric_service import (
    definition_to_yaml,
    parse_rubric_yaml,
    write_rubric_yaml_file,
)

router = APIRouter(prefix="/rubrics", tags=["rubrics"])


@router.get("", response_model=PaginatedResponse)
def list_rubrics(
    question_type: str | None = Query(default=None),
    active_only: bool = Query(default=True),
    pagination: PaginationParams = Depends(),
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
) -> PaginatedResponse:
    query = db.query(Rubric)
    if question_type:
        query = query.filter(Rubric.question_type == question_type)
    if active_only:
        query = query.filter(Rubric.is_active.is_(True))
    total = query.count()
    rows = (
        query.order_by(Rubric.slug.asc(), Rubric.version.desc())
        .offset(pagination.offset)
        .limit(pagination.page_size)
        .all()
    )
    meta = paginate_meta(total, pagination.page, pagination.page_size)
    return PaginatedResponse(items=[RubricOut.model_validate(r).model_dump(mode="json") for r in rows], **meta)


@router.get("/{rubric_id}", response_model=RubricOut)
def get_rubric(
    rubric_id: UUID,
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
) -> RubricOut:
    rubric = db.get(Rubric, rubric_id)
    if rubric is None:
        raise HTTPException(status_code=404, detail="Rubric not found")
    return RubricOut.model_validate(rubric)


@router.post("/validate")
def validate_rubric(
    payload: RubricValidateRequest,
    _user: User = Depends(get_current_user),
) -> dict:
    try:
        if payload.yaml_content:
            defn = parse_rubric_yaml(payload.yaml_content)
        elif payload.definition is not None:
            defn = payload.definition
        else:
            raise ValueError("Provide yaml_content or definition")
    except Exception as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    return {
        "valid": True,
        "definition": defn.model_dump(mode="json"),
        "yaml_content": definition_to_yaml(defn),
    }


@router.post("", response_model=RubricOut, status_code=status.HTTP_201_CREATED)
def create_rubric(
    payload: RubricCreateRequest,
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
) -> RubricOut:
    try:
        if payload.yaml_content:
            defn = parse_rubric_yaml(payload.yaml_content)
            yaml_text = payload.yaml_content
        else:
            defn = payload.definition  # type: ignore[assignment]
            yaml_text = definition_to_yaml(defn)
    except Exception as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    existing = (
        db.query(Rubric)
        .filter(Rubric.slug == defn.slug, Rubric.version == defn.version)
        .first()
    )
    if existing:
        raise HTTPException(
            status_code=409,
            detail=f"Rubric {defn.slug} version {defn.version} already exists",
        )

    record = Rubric(
        slug=defn.slug,
        name=defn.name,
        question_type=defn.question_type,
        version=defn.version,
        description=defn.description,
        yaml_content=yaml_text,
        criteria_json=[c.model_dump(mode="json") for c in defn.criteria],
        thresholds_json=defn.thresholds.model_dump(mode="json"),
        is_active=True,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    write_rubric_yaml_file(defn.slug, yaml_text)
    return RubricOut.model_validate(record)


@router.put("/{rubric_id}", response_model=RubricOut)
def update_rubric_creates_new_version(
    rubric_id: UUID,
    payload: RubricCreateRequest,
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
) -> RubricOut:
    current = db.get(Rubric, rubric_id)
    if current is None:
        raise HTTPException(status_code=404, detail="Rubric not found")

    try:
        if payload.yaml_content:
            defn = parse_rubric_yaml(payload.yaml_content)
        else:
            defn = payload.definition  # type: ignore[assignment]
    except Exception as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    latest_version = (
        db.query(Rubric)
        .filter(Rubric.slug == current.slug)
        .order_by(Rubric.version.desc())
        .first()
    )
    next_version = (latest_version.version + 1) if latest_version else 2
    defn_next = defn.model_copy(update={"slug": current.slug, "version": next_version})
    yaml_text = definition_to_yaml(defn_next)

    record = Rubric(
        slug=defn_next.slug,
        name=defn_next.name,
        question_type=defn_next.question_type,
        version=defn_next.version,
        description=defn_next.description,
        yaml_content=yaml_text,
        criteria_json=[c.model_dump(mode="json") for c in defn_next.criteria],
        thresholds_json=defn_next.thresholds.model_dump(mode="json"),
        is_active=True,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    write_rubric_yaml_file(defn_next.slug, yaml_text)
    return RubricOut.model_validate(record)
