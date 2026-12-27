# Whisper Transcription Accuracy Analysis (WER)

**Deliverable #6 Status:** Measurement tooling implemented (`backend/scripts/eval_wer.py`); **real-audio WER numbers are PENDING real recorded interview samples.** No synthetic or fabricated WER numbers are reported here.

## How to Run the Real Benchmark

1. Place recorded audio samples (`.wav`, `.webm`, `.mp3`, `.m4a`) in `samples/` alongside exact human-verified reference transcripts.
2. Create `samples/wer_manifest.json`:
   ```json
   [
     {"audio": "samples/answer_01.wav", "reference": "Exact spoken text of answer one."},
     {"audio": "samples/answer_02.wav", "reference": "Exact spoken text of answer two."}
   ]
   ```
3. Run (with Whisper + FFmpeg available, e.g. inside the Docker worker container):
   ```bash
   docker compose exec worker python -m scripts.eval_wer --manifest /app/samples/wer_manifest.json
   ```
4. Compare `WHISPER_MODEL=base` (default, fastest) vs `WHISPER_MODEL=small` (higher accuracy, slightly slower). Record latency and WER per clip below.

## Results Log (To Be Populated From Real Runs)

| Sample | Duration (s) | Accent / Mic Notes | Model | Latency (ms) | WER |
|---|---:|---|---|---:|---:|
| *Pending real recording* | — | — | `base` | — | — |
| *Pending real recording* | — | — | `small` | — | — |
