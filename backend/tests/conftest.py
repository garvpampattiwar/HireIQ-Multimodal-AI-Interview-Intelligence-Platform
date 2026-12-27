import os
import sys
from pathlib import Path

import pytest

BACKEND_ROOT = Path(__file__).resolve().parents[1]
PROJECT_ROOT = BACKEND_ROOT.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

# Configure isolated SQLite test DB before importing app modules
TEST_DB = BACKEND_ROOT / "test_hireiq.sqlite"
os.environ["ENV"] = "test"
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB.as_posix()}"
os.environ["CELERY_TASK_ALWAYS_EAGER"] = "true"
os.environ["RUBRICS_DIR"] = str(PROJECT_ROOT / "rubrics")
os.environ["PROMPTS_DIR"] = str(PROJECT_ROOT / "prompts")
os.environ["TEMP_AUDIO_DIR"] = str(BACKEND_ROOT / "test_tmp_audio")
os.environ["REPORTS_DIR"] = str(BACKEND_ROOT / "test_reports")


@pytest.fixture(scope="session", autouse=True)
def cleanup_test_artifacts():
    yield
    import shutil
    from app.core.database import engine
    engine.dispose()
    if TEST_DB.exists():
        TEST_DB.unlink()
    for d in (BACKEND_ROOT / "test_tmp_audio", BACKEND_ROOT / "test_reports"):
        if d.exists():
            shutil.rmtree(d, ignore_errors=True)
