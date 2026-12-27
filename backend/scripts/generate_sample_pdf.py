"""Generate Deliverable #4: sample printable PDF report (clearly labeled illustrative sample)."""
from pathlib import Path
import sys

BACKEND_ROOT = Path(__file__).resolve().parents[1]
PROJECT_ROOT = BACKEND_ROOT.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.services.report_generator import generate_candidate_pdf


def main() -> None:
    out_path = PROJECT_ROOT / "samples" / "sample_evaluation_report.pdf"
    path, size_bytes, checksum = generate_candidate_pdf(
        session_id="SAMPLE-ILLUSTRATIVE-001",
        candidate_name="Sample Candidate (Illustrative)",
        candidate_email="sample.candidate@example.com",
        applied_role="Senior Backend & AI Engineer",
        interview_title="Senior Backend & AI Engineer (Rubric Preview)",
        overall_score=83.25,
        recommendation="proceed",
        dimension_scores={
            "Technical Accuracy": 88.0,
            "Depth & Tradeoffs": 80.0,
            "Problem Solving": 84.0,
            "Content Clarity": 81.0,
        },
        responses_data=[
            {
                "question_prompt": (
                    "Design an asynchronous audio transcription and evaluation pipeline that handles "
                    "burst traffic without blocking HTTP requests. How do you ensure retries, idempotency, "
                    "and temporary audio deletion?"
                ),
                "question_type": "technical",
                "status": "scored",
                "transcript_text": (
                    "[Illustrative sample transcript] I accept audio uploads in FastAPI, store the blob "
                    "temporarily in an ephemeral shared volume or S3 prefix, write an UPLOAD event to PostgreSQL, "
                    "and enqueue a Celery task on Redis returning HTTP 202 immediately. Workers preload Whisper "
                    "and spaCy once at startup, normalize audio to 16kHz mono WAV with PyDub, transcribe in 30-second "
                    "chunks with timestamps, and delete the raw and chunked audio files unconditionally in a finally block. "
                    "Each task uses the response ID as an idempotency key with exponential backoff retries."
                ),
                "nlp_keywords": ["fastapi", "celery", "redis", "whisper", "idempotency", "pydub", "postgresql"],
                "sentiment_json": {"label": "neutral", "compound": 0.0, "informational_only": True},
                "confidence_json": {"words_per_minute": 146.0, "filler_count": 0, "informational_only": True},
                "evaluation": {
                    "validation_status": "valid",
                    "normalized_score": 83.25,
                    "summary": (
                        "Illustrative rubric evaluation demonstrating ReportLab layout, criterion breakdown, "
                        "vector radar chart, verbatim transcript block, and informational NLP separation."
                    ),
                    "criterion_scores": [
                        {
                            "criterion_name": "Technical Accuracy",
                            "weight": 0.35,
                            "score": 4.4,
                            "rationale": "Correctly describes non-blocking 202 upload, Celery/Redis queueing, and 16kHz normalization.",
                        },
                        {
                            "criterion_name": "Depth & Tradeoff Reasoning",
                            "weight": 0.30,
                            "score": 4.0,
                            "rationale": "Addresses idempotency keys, exponential backoff, and guaranteed temp-file cleanup.",
                        },
                        {
                            "criterion_name": "Problem-Solving Structure",
                            "weight": 0.20,
                            "score": 4.2,
                            "rationale": "Logical end-to-end flow from ingestion through cleanup and retries.",
                        },
                        {
                            "criterion_name": "Content Clarity & Precision",
                            "weight": 0.15,
                            "score": 4.05,
                            "rationale": "Uses precise engineering terminology throughout.",
                        },
                    ],
                },
            }
        ],
        output_path=out_path,
    )
    print(f"Generated {path} ({size_bytes} bytes, sha256={checksum})")


if __name__ == "__main__":
    main()
