import math
import struct
import time
import wave
from io import BytesIO
from pathlib import Path

from fastapi.testclient import TestClient

from app.core.database import Base, SessionLocal, engine
from app.main import app
from app.models.models import InterviewSession, Question, Response
from app.services.transcriber import TranscriptionResult
from app.workers.tasks import execute_answer_pipeline
from scripts.seed_demo import seed


def _wav_bytes(duration_sec: float = 1.0) -> bytes:
    buf = BytesIO()
    rate = 16000
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        frames = bytearray()
        for i in range(int(duration_sec * rate)):
            val = int(5000 * math.sin(2.0 * math.pi * 440.0 * i / rate))
            frames.extend(struct.pack("<h", val))
        wf.writeframes(bytes(frames))
    return buf.getvalue()


def test_end_to_end_api_and_pipeline_flow():
    Base.metadata.create_all(bind=engine)
    seed()

    with TestClient(app) as client:
        # 1. Health check & latency measurement
        t0 = time.perf_counter()
        health = client.get("/api/v1/health")
        health_ms = (time.perf_counter() - t0) * 1000.0
        assert health.status_code == 200
        assert health.json()["status"] == "ok"
        assert health_ms < 300.0

        # 2. Manager auth guard
        assert client.get("/api/v1/candidates").status_code == 401
        login = client.post(
            "/api/v1/auth/login",
            json={"email": "manager@hireiq.local", "password": "ChangeMeNow!123"},
        )
        assert login.status_code == 200
        token = login.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        # 3. Rubrics synced from YAML
        rubrics = client.get("/api/v1/rubrics", headers=headers)
        assert rubrics.status_code == 200
        assert rubrics.json()["total"] >= 2

        # 4. Create unique candidate session link
        interviews = client.get("/api/v1/interviews", headers=headers)
        assert interviews.status_code == 200
        interview_id = interviews.json()["items"][0]["id"]
        question_id = interviews.json()["items"][0]["questions"][0]["id"]

        created = client.post(
            "/api/v1/sessions",
            headers=headers,
            json={
                "interview_id": interview_id,
                "candidate_name": "Jordan Lee",
                "candidate_email": "jordan.test@example.com",
            },
        )
        assert created.status_code == 201
        sess_token = created.json()["access_token"]
        session_id = created.json()["session_id"]

        # 5. Candidate loads session & starts
        pub = client.get(f"/api/v1/public/sessions/{sess_token}")
        assert pub.status_code == 200
        assert len(pub.json()["questions"]) >= 3
        assert client.post(f"/api/v1/public/sessions/{sess_token}/start").status_code == 200

        # 6. Upload raw WAV (simulate answer submission) via HTTP — must not block on AI!
        # Save directly via temp store + execute pipeline with stubbed Whisper/LLM for deterministic CI test
        from app.services.audio_store import TempAudioStore
        from app.models.models import Response as RespModel
        from uuid import UUID

        audio_store = TempAudioStore()
        audio_key = audio_store.save_bytes(_wav_bytes(1.2), "answer.wav")
        db = SessionLocal()
        try:
            resp = RespModel(
                session_id=UUID(session_id),
                question_id=UUID(question_id),
                status="uploaded",
            )
            db.add(resp)
            db.commit()
            db.refresh(resp)
            response_id = str(resp.id)
        finally:
            db.close()

        def fake_transcribe(_paths):
            return TranscriptionResult(
                text="We enqueue transcription tasks in Celery backed by Redis with idempotent retries and delete audio right after.",
                segments=[{"start": 0.0, "end": 4.2, "text": "We enqueue transcription tasks in Celery backed by Redis with idempotent retries and delete audio right after."}],
                language="en",
                model_name="base",
                device="cpu",
                latency_ms=120,
            )

        def fake_llm(_sys, _usr, _model):
            import json
            return json.dumps({
                "criterion_scores": [
                    {"criterion_key": "technical_accuracy", "score": 4.5, "rationale": "Accurate async architecture.", "evidence": "Celery backed by Redis"},
                    {"criterion_key": "depth_and_tradeoffs", "score": 4.0, "rationale": "Covers retries and cleanup.", "evidence": "idempotent retries"},
                    {"criterion_key": "problem_solving_structure", "score": 4.0, "rationale": "Clear sequence.", "evidence": "delete audio right after"},
                    {"criterion_key": "communication_clarity", "score": 4.5, "rationale": "Concise technical terms.", "evidence": "enqueue transcription tasks"},
                ],
                "summary": "Strong concise architectural answer.",
                "strengths": ["Clear queue decoupling", "Explicit cleanup policy"],
                "gaps": ["Could mention DLQ monitoring"],
                "evidence_quotes": ["Celery backed by Redis"],
                "prompt_injection_detected": False,
            })

        result = execute_answer_pipeline(
            response_id=response_id,
            audio_key=audio_key,
            task_id="pytest-task-1",
            llm_callable=fake_llm,
            transcribe_callable=fake_transcribe,
        )
        assert result["status"] == "scored"
        assert result["audio_deleted"] is True
        assert not audio_store.resolve_path(audio_key).exists()

        # 7. Complete session -> auto-generates PDF report
        complete = client.post(f"/api/v1/public/sessions/{sess_token}/complete")
        assert complete.status_code == 202

        # 8. Dashboard pagination + detail + compare + PDF download
        t1 = time.perf_counter()
        cands = client.get("/api/v1/candidates?page=1&page_size=10", headers=headers)
        cand_ms = (time.perf_counter() - t1) * 1000.0
        assert cands.status_code == 200
        assert cands.json()["total"] >= 1
        assert cand_ms < 300.0

        detail = client.get(f"/api/v1/sessions/{session_id}", headers=headers)
        assert detail.status_code == 200
        assert detail.json()["recommendation"] == "proceed"
        assert detail.json()["overall_score"] > 80.0
        assert len(detail.json()["pipeline_events"]) >= 4

        cmp_res = client.get(f"/api/v1/candidates/compare?session_ids={session_id}", headers=headers)
        assert cmp_res.status_code == 200
        assert len(cmp_res.json()["candidates"]) == 1

        pdf = client.get(f"/api/v1/sessions/{session_id}/report", headers=headers)
        assert pdf.status_code == 200
        assert pdf.headers["content-type"] == "application/pdf"
        assert pdf.content.startswith(b"%PDF-")

        # 9. Human override workflow
        override = client.post(
            f"/api/v1/sessions/{session_id}/responses/{response_id}/override",
            headers=headers,
            json={"normalized_score": 68.0, "reason": "Manual calibration test", "recommendation": "hold"},
        )
        assert override.status_code == 200
        assert override.json()["session_recommendation"] == "hold"
