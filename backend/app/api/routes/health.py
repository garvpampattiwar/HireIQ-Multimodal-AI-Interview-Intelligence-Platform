import socket
from urllib.parse import urlparse

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.services.audio_processor import check_ffmpeg_available
from app.workers.celery_app import celery_app

router = APIRouter(tags=["health"])


def _check_redis_fast(redis_url: str, timeout_sec: float = 0.1) -> bool:
    """Non-blocking Redis ping with tight timeout so /health stays well under 300ms."""
    try:
        parsed = urlparse(redis_url)
        host = parsed.hostname or "127.0.0.1"
        if host == "localhost":
            host = "127.0.0.1"
        port = parsed.port or 6379
        with socket.create_connection((host, port), timeout=timeout_sec):
            pass
        import redis  # type: ignore

        r = redis.from_url(redis_url, socket_connect_timeout=timeout_sec, socket_timeout=timeout_sec)
        return bool(r.ping())
    except Exception:
        return False


@router.get("/health")
def health_check(db: Session = Depends(get_db)) -> dict:
    settings = get_settings()
    db_ok = False
    try:
        db.execute(text("SELECT 1"))
        db_ok = True
    except Exception:
        db_ok = False

    redis_ok = _check_redis_fast(settings.redis_url)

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
