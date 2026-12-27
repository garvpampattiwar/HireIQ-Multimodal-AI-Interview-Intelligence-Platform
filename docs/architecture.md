# HireIQ System Architecture

HireIQ is a decoupled, horizontally scalable multimodal AI interview platform combining browser audio capture, asynchronous speech-to-text, informational NLP enrichment, strict Pydantic-validated LLM evaluation, and programmatic PDF reporting.

## End-to-End Architecture Diagram

```mermaid
flowchart LR
    subgraph Client["Frontend (React 18 + TS + Vite)"]
        CUI["Candidate Session UI\nMediaRecorder + Live Waveform\nUpload w/ Retry"]
        MUI["Manager Console\nPaginated List, Compare,\nTranscript Replay, YAML Rubrics"]
    end

    subgraph API["FastAPI Backend (Python 3.12)"]
        REST["REST API + JWT Auth\nNon-blocking (<300ms target)"]
        RUBRIC["YAML Rubric Loader\n& Prompt Builder"]
    end

    subgraph Data["Persistence & Broker"]
        PG[("PostgreSQL\nIndexed SQLAlchemy ORM")]
        REDIS[("Redis\nCelery Broker & Backend")]
        TEMP["TempAudioStore\nEphemeral Volume / S3-ready"]
        PDFS["Report Store\nReportLab PDFs"]
    end

    subgraph Worker["Celery Workers (Horizontally Scalable)"]
        INIT["worker_process_init\nPreload Whisper + spaCy + VADER"]
        S1["1. PyDub Normalize & Chunk\n(16kHz Mono PCM WAV)"]
        S2["2. Whisper Transcribe\n(base/small, timestamps, GPU if avail)"]
        S3["3. Delete Audio\n(guaranteed finally block)"]
        S4["4. NLP Enrichment\n(spaCy + VADER + fluency)\nInformational only"]
        S5["5. LLM Evaluation\n(Gemini / OpenAI -> Pydantic JSON)\nRetry -> manual_review"]
        S6["6. ReportLab PDF\n(SpiderChart Radar + Transcripts)"]
    end

    CUI -->|"POST audio blob"| REST
    MUI -->|"Dashboard / Rubrics / PDF"| REST
    REST -->|"202 Accepted + task_id"| CUI
    REST --> PG
    REST --> TEMP
    REST --> REDIS
    REDIS --> S1 --> S2 --> S3 --> S4 --> S5 --> S6
    INIT -.-> S2
    INIT -.-> S4
    S1 --> TEMP
    S2 --> PG
    S4 --> PG
    S5 --> PG
    S6 --> PDFS
    S6 --> PG
    PG --> REST
```

## Async Pipeline Stage State Machine

Every stage transition persists a safe metadata record (never transcript content) to `pipeline_events`:

```text
UPLOAD -> TRANSCRIBE -> ANALYZE -> SCORE -> REPORT
```

1. **UPLOAD (`POST /api/v1/public/sessions/{token}/answers/{question_id}`):** Validates session token and upload size, saves audio briefly to `TempAudioStore`, inserts `Response(status="uploaded")`, enqueues `hireiq.process_answer` on Celery/Redis, emits `UPLOAD=succeeded`, and returns `202 Accepted` immediately so the candidate advances to the next question.
2. **TRANSCRIBE:** Worker converts audio to 16kHz mono 16-bit PCM WAV via PyDub, splits long answers into 30s chunks, runs preloaded open-source Whisper (`base` default, configurable to `small`, CUDA if available), merges timestamped segments, and **unconditionally deletes the raw and chunked audio files in a `finally` block**.
3. **ANALYZE:** Runs preloaded spaCy (`en_core_web_sm`) for keywords/entities, VADER for polarity, and transcript/segment timing heuristics (WPM, filler count, long pauses). All signals are flagged `informational_only: true` and are **never** passed to the LLM scoring prompt or recommendation formula.
4. **SCORE:** Renders external YAML rubric criteria + external prompt templates with candidate transcript strictly wrapped in `<candidate_transcript>` tags. Validates provider response against `LLMEvaluationOutput` (Pydantic `extra="forbid"` + exact rubric criterion keys). Invalid output triggers bounded retries; persistent failure stores `validation_status="manual_review"` and `normalized_score=None` — **never** inventing a score.
5. **REPORT:** Deterministic weighted formula computes `overall_score` and `Proceed / Hold / Reject / Manual Review`. ReportLab renders a light, printable PDF containing a vector `SpiderChart`, per-question criterion breakdown, verbatim transcripts, informational NLP footer, and human-decision disclaimer.

## Security & Scaling Guarantees
- **No shared in-memory state between workers:** Multiple Celery worker containers can consume from Redis concurrently.
- **Model preloading:** Whisper, spaCy, and VADER load once per worker process via `@worker_process_init`.
- **Server-side secrets:** `GEMINI_API_KEY` / `OPENAI_API_KEY` never enter frontend bundles.
- **Transcript log redaction:** Production JSON logger strips sensitive keys (`transcript`, `token`, `api_key`, `password`, `authorization`).
- **Database pagination & indexing:** Every list route enforces bounded `page`/`page_size` (max 100) backed by B-tree composite indexes.
