"""
Whisper Word Error Rate (WER) evaluation script (Deliverable #6).
Usage:
    python -m scripts.eval_wer --manifest samples/wer_manifest.json

Manifest JSON format:
[
  {"audio": "samples/answer1.wav", "reference": "exact spoken reference text"}
]
"""
import argparse
import json
import time
from pathlib import Path

from app.services.audio_processor import normalize_and_chunk_audio
from app.services.transcriber import transcribe_chunks


def compute_wer_fallback(ref: str, hyp: str) -> float:
    r_words = ref.lower().split()
    h_words = hyp.lower().split()
    if not r_words:
        return 0.0 if not h_words else 1.0
    dp = [[0] * (len(h_words) + 1) for _ in range(len(r_words) + 1)]
    for i in range(len(r_words) + 1):
        dp[i][0] = i
    for j in range(len(h_words) + 1):
        dp[0][j] = j
    for i in range(1, len(r_words) + 1):
        for j in range(1, len(h_words) + 1):
            cost = 0 if r_words[i - 1] == h_words[j - 1] else 1
            dp[i][j] = min(dp[i - 1][j] + 1, dp[i][j - 1] + 1, dp[i - 1][j - 1] + cost)
    return round(dp[-1][-1] / len(r_words), 4)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", required=True)
    args = parser.parse_args()

    manifest = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
    results = []
    for item in manifest:
        audio_path = Path(item["audio"])
        norm = normalize_and_chunk_audio(audio_path)
        t0 = time.perf_counter()
        tr = transcribe_chunks(norm.chunk_paths)
        elapsed_ms = int((time.perf_counter() - t0) * 1000)
        wer = compute_wer_fallback(item["reference"], tr.text)
        results.append(
            {
                "audio": str(audio_path),
                "duration_sec": norm.duration_sec,
                "model": tr.model_name,
                "latency_ms": elapsed_ms,
                "wer": wer,
            }
        )
        # Clean normalized temp files
        norm.normalized_path.unlink(missing_ok=True)
        for p in norm.chunk_paths:
            p.unlink(missing_ok=True)

    avg_wer = sum(r["wer"] for r in results) / len(results) if results else 0.0
    print(json.dumps({"samples": results, "average_wer": round(avg_wer, 4)}, indent=2))


if __name__ == "__main__":
    main()
