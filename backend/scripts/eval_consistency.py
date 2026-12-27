"""
LLM Scoring Consistency benchmark: runs the same rubric + transcript N times
against the configured LLM provider and reports score mean, std dev, min, max.
Usage:
    python -m scripts.eval_consistency --runs 5
"""
import argparse
import json
import statistics
from pathlib import Path

from app.services.llm_evaluator import evaluate_answer
from app.services.rubric_service import parse_rubric_yaml


SAMPLE_QUESTION = (
    "Design an asynchronous audio transcription pipeline that avoids blocking HTTP requests."
)
SAMPLE_TRANSCRIPT = (
    "I would accept the audio upload via FastAPI, write it briefly to an ephemeral volume or S3 prefix, "
    "persist an UPLOAD state row in PostgreSQL, and enqueue a Celery task on Redis returning HTTP 202. "
    "Workers preload Whisper once per process, normalize audio to 16kHz mono WAV with PyDub, transcribe "
    "in chunks with timestamps, and unconditionally delete the audio in a finally block."
)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=5)
    args = parser.parse_args()

    rubric_path = Path(__file__).resolve().parents[2] / "rubrics" / "technical_backend.yaml"
    rubric = parse_rubric_yaml(rubric_path.read_text(encoding="utf-8"))
    criteria = [c.model_dump(mode="json") for c in rubric.criteria]

    scores = []
    latencies = []
    for i in range(args.runs):
        res = evaluate_answer(
            question_text=SAMPLE_QUESTION,
            question_type=rubric.question_type,
            transcript_text=SAMPLE_TRANSCRIPT,
            rubric_name=rubric.name,
            rubric_slug=rubric.slug,
            rubric_version=rubric.version,
            rubric_criteria=criteria,
        )
        print(f"Run {i+1}: status={res.validation_status} score={res.normalized_score} latency_ms={res.latency_ms}")
        if res.normalized_score is not None:
            scores.append(res.normalized_score)
            latencies.append(res.latency_ms)

    summary = {
        "valid_runs": len(scores),
        "total_runs": args.runs,
        "mean_score": round(statistics.mean(scores), 2) if scores else None,
        "stdev_score": round(statistics.stdev(scores), 2) if len(scores) > 1 else 0.0,
        "min_score": min(scores) if scores else None,
        "max_score": max(scores) if scores else None,
        "mean_latency_ms": round(statistics.mean(latencies), 1) if latencies else None,
    }
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
