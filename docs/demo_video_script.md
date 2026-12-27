# HireIQ — 5-Minute Demo Video Script

**Target Duration:** ~5:00 minutes  
**Deliverable:** Supports Deliverable #3 (sample session recording) & Day 10 demo video.

---

### 0:00 – 0:40 | Problem & Architecture Overview
- Show the **HireIQ Home Gateway** (`#05080A` console aesthetic, clean layout).
- Briefly show `docs/architecture.md` diagram:
  - Explain non-blocking HTTP uploads (`202 Accepted`), Celery + Redis async queue, preloaded Whisper (`base`/`small`) + spaCy + VADER, PyDub normalization & guaranteed audio deletion, strict Pydantic LLM validation (`gemini-3.8-flash` / `gpt-5.4-mini`), and ReportLab PDF generation.
- Emphasize fairness: **sentiment and confidence are informational only**, prompts forbid demographic bias, and **a human always makes the final decision**.

### 0:40 – 1:40 | Manager Console: Rubrics, Question Bank & Invite Link
- Sign in at `/login`.
- Open **Rubrics** (`/rubrics`): inspect `technical_backend.yaml`, click **Validate YAML** to show strict weight-sum validation (`1.0`). Mention editing creates a new immutable version.
- Open **Question Bank** (`/questions`): show paginated technical & behavioral questions.
- Return to **Candidates** (`/dashboard`), click **+ Invite Candidate**, generate a unique one-time interview link.

### 1:40 – 3:10 | Candidate Interview Session Flow
- Open the generated `/interview/{token}` link in a fresh tab.
- Show **Preflight Mic Check** with the **live Web Audio API waveform** responding to real speech.
- Click **Begin Interview**: show Question 1, countdown timer bar, live recording waveform, stop & submit.
- Point out the **live pipeline status log** (`UPLOAD > TRANSCRIBE > ANALYZE > SCORE > REPORT`) updating from real backend `pipeline_events` while moving straight to Question 2.
- Finish the session and show the confirmation screen.

### 3:10 – 4:20 | Manager Review, Replay, Comparison & PDF Report
- Refresh `/dashboard`: show paginated candidate list with score, recommendation badge (`Proceed / Hold / Reject`), and progress.
- Select two candidates → open **Side-by-Side Comparison** (`/compare`).
- Click **Inspect** on the completed session:
  - Show the **Skill Dimension Radar Chart** and overall content score.
  - Confirm the **`AUDIO DELETED`** badge and timestamped transcript replay.
  - Point out the clearly separated **Informational NLP Signals** (keywords, VADER sentiment, WPM, fillers).
  - Show **Human Override** audit controls.
- Click **Download PDF Report** and open the light, printable ReportLab PDF showing the vector radar chart, criterion table, verbatim transcript, and fairness notice.

### 4:20 – 5:00 | Fairness, Testing & Wrap-Up
- Briefly show `docs/ai_bias_review.md` and `backend/tests/` (`pytest` output).
- Mention Docker Compose multi-service deployment (`db`, `redis`, `api`, `worker`, `frontend`) and Render blueprint (`render.yaml`).
- Close with key engineering takeaways: zero blocking AI calls, strict Pydantic validation with `manual_review` fallback (never inventing scores), and real-time transparent pipeline observability.
