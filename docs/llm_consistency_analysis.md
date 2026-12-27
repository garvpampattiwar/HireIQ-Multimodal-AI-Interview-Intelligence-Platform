# LLM Scoring Consistency Analysis

**Status:** Measurement tooling implemented (`backend/scripts/eval_consistency.py`); **live consistency variance numbers are PENDING a configured `GEMINI_API_KEY` or `OPENAI_API_KEY`.** No fabricated variance figures are reported here.

## How to Run

With a live API key in `.env`:

```bash
cd backend
python -m scripts.eval_consistency --runs 5
```

This evaluates the same rubric (`rubrics/technical_backend.yaml`) and reference transcript 5 times at `LLM_TEMPERATURE=0.0`, reporting:
- Valid Pydantic parse rate (`valid_runs / total_runs`)
- Mean normalized score (0–100)
- Standard deviation, min, and max
- Mean LLM latency (ms)

## Results Log (To Be Populated From Live Runs)

| Provider | Model | Runs | Valid Rate | Mean Score | Std Dev | Min / Max | Mean Latency (ms) |
|---|---|---:|---:|---:|---:|---:|---:|
| *Pending live API key* | `gemini-3.8-flash` | — | — | — | — | — | — |
| *Pending live API key* | `gpt-5.4-mini` | — | — | — | — | — | — |
