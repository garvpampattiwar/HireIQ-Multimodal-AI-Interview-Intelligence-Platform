from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.services.audio_processor import check_ffmpeg_available
from app.workers.celery_app import celery_app

router = APIRouter(tags=["health"])


@router.get("/health")
def health_check(db: Session = Depends(get_db)) -> dict:
    settings = get_settings()
    db_ok = False
    try:
        db.execute(text("SELECT 1"))
        db_ok = True
    except Exception:
        db_ok = False

    redis_ok = False
    try:
        import redis  # type: ignore

        r = redis.from_url(settings.redis_url, socket_connect_timeout=1, socket_timeout=1)
        redis_ok = bool(r.ping())
    except Exception:
        redis_ok = False

    return {
        "status": "ok" if db_ok else "degraded",
        "service": settings.app_name,
        "env": settings.env,
        "database": "up" if db_ok else "down",
        "redis": "up" if redis_ok else "unavailable",
        "celery_configured": celery_app is not None,
        "ffmpeg_available": check_ffmpeg_available(),
        "whisper_model": settings.whisper_model,
        "llm_provider": settings.llm_provider,
        "llm_model": settings.openai_model if settings.llm_provider == "openai" else settings.gemini_model,
    }
