# HireIQ — Multimodal AI Interview Intelligence Platform

End-to-end AI interview platform built with **React 18 + TypeScript (Vite)**, **FastAPI (Python 3.12)**, **PostgreSQL + SQLAlchemy**, **Celery + Redis**, **open-source Whisper**, **Gemini / OpenAI (switchable via `.env`)**, **spaCy**, **VADER**, **PyDub**, **ReportLab**, and **Docker Compose**.

> **Human-in-the-Loop Guarantee:** HireIQ scores strictly answer content against external YAML rubrics. Sentiment polarity and fluency/confidence heuristics are displayed as *informational only* and never modify scores or hiring recommendations. Raw audio files are deleted automatically after transcription. A human hiring manager always makes the final decision.

---

## Architecture

See [docs/architecture.md](docs/architecture.md) for the full Mermaid diagram, task pipeline state machine (`UPLOAD > TRANSCRIBE > ANALYZE > SCORE > REPORT`), security controls, and scaling design.

## Quick Start (Docker Compose — Recommended)

1. Copy `.env.example` to `.env` and set your secrets (`SECRET_KEY`, `GEMINI_API_KEY` or `OPENAI_API_KEY`, `SEED_MANAGER_PASSWORD`):
   ```bash
   cp .env.example .env
   ```
2. Start all services (PostgreSQL, Redis, FastAPI API, Celery worker with Whisper/FFmpeg/spaCy, Nginx-served React frontend):
   ```bash
   docker compose up --build
   ```
3. Open:
   - Frontend: `http://localhost:5173`
   - FastAPI Swagger docs: `http://localhost:8000/docs`
   - Health check: `http://localhost:8000/api/v1/health`

Default seed manager credentials (override via `.env` before deploying):
- Email: `manager@hireiq.local`
- Password: `ChangeMeNow!123`

## Local Development (Without Docker)

**Prerequisites:** Python 3.12, Node 20+, PostgreSQL, Redis, and **FFmpeg** on `PATH` (required by PyDub and Whisper for non-WAV formats such as browser `.webm`/`.ogg`).

```bash
# Backend
cd backend
pip install -r requirements.txt
python -m spacy download en_core_web_sm
alembic upgrade head
python -m scripts.seed_demo
uvicorn app.main:app --reload --port 8000

# Separate terminal: Celery Worker
celery -A app.workers.celery_app:celery_app worker --loglevel=info --concurrency=1

# Separate terminal: Frontend
cd frontend
npm install
npm run dev
```

## Key Environment Variables

See [.env.example](.env.example) for the complete reference:

| Variable | Default | Notes |
|---|---|---|
| `DATABASE_URL` | `postgresql+psycopg://...` | PostgreSQL connection string |
| `REDIS_URL` / `CELERY_BROKER_URL` | `redis://redis:6379/0` | Async task broker |
| `LLM_PROVIDER` | `gemini` | Switchable: `gemini` or `openai` (server-side only) |
| `GEMINI_MODEL` | `gemini-3.8-flash` | Active Flash-tier model (`GEMINI_API_KEY` required) |
| `OPENAI_MODEL` | `gpt-5.4-mini` | Active mini model (`gpt-4o-mini` / `gpt-4o` also supported) |
| `WHISPER_MODEL` | `base` | Configurable to `tiny`, `base`, or `small` |
| `WHISPER_DEVICE` | `auto` | Uses CUDA GPU automatically when available |
| `THRESHOLD_PROCEED` / `THRESHOLD_HOLD` | `75` / `50` | Deterministic content-only recommendation thresholds |
| `ENV` | `development` | Set `production` to enable redacted JSON stdout logs |

## Testing & Benchmarks

```bash
# Backend unit & API integration tests
cd backend
python -m pytest -v

# Whisper WER benchmark (requires real recordings + FFmpeg + Whisper)
python -m scripts.eval_wer --manifest ../samples/wer_manifest.json

# LLM scoring consistency benchmark (requires live API key)
python -m scripts.eval_consistency --runs 5

# Frontend typecheck, production build & Playwright E2E
cd frontend
npm run typecheck
npm run build
npm run test:e2e
```

## Deployment (Render / Railway)

A ready-to-use Render Blueprint is included at [render.yaml](render.yaml) (PostgreSQL, Redis, FastAPI web service, Celery worker, static Vite frontend). Set `GEMINI_API_KEY` or `OPENAI_API_KEY` and `CORS_ORIGINS` in the Render dashboard. For Railway, deploy each Dockerfile (`backend/Dockerfile`, `frontend/Dockerfile`) alongside Railway PostgreSQL and Redis plugins.

## Deliverables Checklist

1. **Deployment Blueprint:** [render.yaml](render.yaml) *(live URL requires user cloud account & secrets)*
2. **Full Repository + Docker Compose:** [docker-compose.yml](docker-compose.yml), `backend/`, `frontend/`
3. **Demo Session Script:** [docs/demo_video_script.md](docs/demo_video_script.md) *(video recording pending live capture)*
4. **Sample PDF Report:** `samples/sample_evaluation_report.pdf` *(illustrative ReportLab output generated from test pipeline)*
5. **Prompts & Rubric YAMLs:** [prompts/](prompts/), [rubrics/](rubrics/)
6. **Whisper WER Analysis:** [docs/whisper_wer_analysis.md](docs/whisper_wer_analysis.md) + [backend/scripts/eval_wer.py](backend/scripts/eval_wer.py) *(awaiting real audio recordings)*
7. **Dashboard Screenshots:** `docs/screenshots/` *(pending live browser capture)*
8. **Architecture Diagram:** [docs/architecture.md](docs/architecture.md)
9. **AI Bias Review:** [docs/ai_bias_review.md](docs/ai_bias_review.md)
10. **README:** This document + [.env.example](.env.example)
