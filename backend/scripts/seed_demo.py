"""
Idempotent seed script: creates default manager login, syncs YAML rubrics,
and creates a clean starter interview template + question bank items.
Does NOT fabricate fake candidate evaluations or fake scores.
"""
from app.core.config import get_settings
from app.core.database import Base, SessionLocal, engine
from app.core.security import hash_password
from app.models.models import Interview, Question, Rubric, User
from app.services.rubric_service import sync_rubrics_from_disk


def seed() -> None:
    settings = get_settings()
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        rubrics = sync_rubrics_from_disk(db)
        tech_rubric = next((r for r in rubrics if r.question_type == "technical"), None)
        behav_rubric = next((r for r in rubrics if r.question_type == "behavioral"), None)

        manager = db.query(User).filter(User.email == settings.seed_manager_email.lower()).first()
        if manager is None:
            manager = User(
                email=settings.seed_manager_email.lower(),
                password_hash=hash_password(settings.seed_manager_password),
                full_name=settings.seed_manager_name,
                role="admin",
            )
            db.add(manager)
            db.flush()

        existing_interview = db.query(Interview).filter(Interview.title == "Senior Backend & AI Engineer").first()
        if existing_interview is None:
            interview = Interview(
                title="Senior Backend & AI Engineer",
                role_name="Backend / AI Engineer",
                description="Structured technical and behavioral interview template evaluating distributed systems and ownership.",
                default_time_limit_sec=180,
                rubric_id=tech_rubric.id if tech_rubric else None,
                created_by=manager.id,
                is_active=True,
            )
            db.add(interview)
            db.flush()

            starter_questions = [
                (
                    "Design an asynchronous audio transcription and evaluation pipeline that handles burst traffic without blocking HTTP requests. How do you ensure retries, idempotency, and temporary audio deletion?",
                    "technical",
                    tech_rubric.id if tech_rubric else None,
                    180,
                    0,
                    ["system-design", "queues", "reliability"],
                ),
                (
                    "How do you prevent prompt injection and validate structured JSON outputs from an LLM in a production backend service?",
                    "technical",
                    tech_rubric.id if tech_rubric else None,
                    150,
                    1,
                    ["llm", "security", "validation"],
                ),
                (
                    "Tell me about a time you disagreed with a technical decision on your team. How did you handle the discussion, what actions did you personally take, and what was the measurable outcome?",
                    "behavioral",
                    behav_rubric.id if behav_rubric else None,
                    180,
                    2,
                    ["collaboration", "conflict", "ownership"],
                ),
            ]
            for prompt, qtype, rid, limit_sec, order_idx, tags in starter_questions:
                db.add(
                    Question(
                        interview_id=interview.id,
                        rubric_id=rid,
                        prompt_text=prompt,
                        question_type=qtype,
                        time_limit_sec=limit_sec,
                        order_index=order_idx,
                        is_bank_item=True,
                        tags_json=tags,
                    )
                )

        db.commit()
        print(f"Seed complete. Manager email: {settings.seed_manager_email}")
    finally:
        db.close()


if __name__ == "__main__":
    seed()
