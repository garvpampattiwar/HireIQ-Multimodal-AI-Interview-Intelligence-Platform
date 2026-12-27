"""
Latency benchmark verifying HireIQ performance targets:
  - Standard API responses < 300ms (excluding async AI tasks)
  - Reports real measured p50/p95 latencies (never hardcodes target numbers)

Usage:
    python -m scripts.benchmark_latency
"""
import json
import os
import statistics
import sys
import time
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
PROJECT_ROOT = BACKEND_ROOT.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

os.environ.setdefault("ENV", "test")
os.environ.setdefault("DATABASE_URL", f"sqlite:///{(BACKEND_ROOT / 'bench_hireiq.sqlite').as_posix()}")
os.environ.setdefault("RUBRICS_DIR", str(PROJECT_ROOT / "rubrics"))
os.environ.setdefault("PROMPTS_DIR", str(PROJECT_ROOT / "prompts"))

from fastapi.testclient import TestClient

from app.core.database import Base, engine
from app.main import app
from scripts.seed_demo import seed


def _measure(fn, runs: int = 10) -> dict:
    samples = []
    for _ in range(runs):
        t0 = time.perf_counter()
        res = fn()
        samples.append((time.perf_counter() - t0) * 1000.0)
        assert res.status_code < 400, f"Unexpected status {res.status_code}"
    samples.sort()
    p95_idx = min(len(samples) - 1, int(round(0.95 * (len(samples) - 1))))
    return {
        "runs": runs,
        "min_ms": round(samples[0], 2),
        "p50_ms": round(statistics.median(samples), 2),
        "p95_ms": round(samples[p95_idx], 2),
        "max_ms": round(samples[-1], 2),
        "under_300ms": samples[p95_idx] < 300.0,
    }


def main() -> None:
    Base.metadata.create_all(bind=engine)
    seed()
    try:
        with TestClient(app) as client:
            login = client.post(
                "/api/v1/auth/login",
                json={"email": "manager@hireiq.local", "password": "ChangeMeNow!123"},
            )
            token = login.json()["access_token"]
            headers = {"Authorization": f"Bearer {token}"}

            report = {
                "GET /api/v1/health": _measure(lambda: client.get("/api/v1/health")),
                "GET /api/v1/candidates?page=1&page_size=20": _measure(
                    lambda: client.get("/api/v1/candidates?page=1&page_size=20", headers=headers)
                ),
                "GET /api/v1/rubrics": _measure(
                    lambda: client.get("/api/v1/rubrics", headers=headers)
                ),
                "GET /api/v1/questions": _measure(
                    lambda: client.get("/api/v1/questions", headers=headers)
                ),
            }
            print(json.dumps(report, indent=2))
    finally:
        engine.dispose()
        bench_db = BACKEND_ROOT / "bench_hireiq.sqlite"
        if bench_db.exists():
            bench_db.unlink()


if __name__ == "__main__":
    main()
