import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import auth, health, interviews, manager_sessions, public_sessions, rubrics
from app.core.config import get_settings
from app.core.database import Base, SessionLocal, engine
from app.core.logging import configure_logging
from app.services.rubric_service import sync_rubrics_from_disk

configure_logging()
settings = get_settings()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Ensure FFmpeg (system or bundled imageio-ffmpeg) is on PATH before audio tasks run
    try:
        from app.services.audio_processor import ensure_ffmpeg_on_path

        ensure_ffmpeg_on_path()
    except Exception:
        pass
    # Ensure schema exists for local dev; in Docker Compose Alembic runs first.
    if settings.env != "production":
        Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        sync_rubrics_from_disk(db)
    except Exception:
        pass
    finally:
        db.close()
    yield


app = FastAPI(
    title="HireIQ — Multimodal AI Interview Intelligence Platform",
    version="1.0.0",
    description="Async audio transcription, rubric-aligned LLM evaluation, NLP enrichment, and PDF reporting.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def add_response_timing_header(request: Request, call_next):
    start = time.perf_counter()
    response = await call_next(request)
    elapsed_ms = (time.perf_counter() - start) * 1000.0
    response.headers["X-Response-Time-Ms"] = f"{elapsed_ms:.2f}"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    return response


prefix = settings.api_v1_prefix
app.include_router(health.router, prefix=prefix)
app.include_router(auth.router, prefix=prefix)
app.include_router(rubrics.router, prefix=prefix)
app.include_router(interviews.router, prefix=prefix)
app.include_router(public_sessions.router, prefix=prefix)
app.include_router(manager_sessions.router, prefix=prefix)
