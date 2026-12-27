import os
import re
import uuid
from pathlib import Path

from app.core.config import get_settings

_SAFE_EXT = re.compile(r"^\.[a-z0-9]{1,8}$")


class TempAudioStore:
    """
    Ephemeral temporary audio storage abstraction.
    Uses a shared temp volume in Docker Compose (horizontally scalable across
    workers on the same host) and can be swapped for S3/R2 ephemeral buckets
    with lifecycle expiration in distributed deployments.

    INVARIANT: Every stored audio artifact is deleted in a finally block
    immediately after Whisper transcription completes (or retries exhaust).
    """

    def __init__(self, base_dir: str | None = None) -> None:
        settings = get_settings()
        self.base_dir = Path(base_dir or settings.temp_audio_dir).resolve()
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def save_bytes(self, data: bytes, original_filename: str = "answer.webm") -> str:
        ext = Path(original_filename).suffix.lower()
        if not _SAFE_EXT.match(ext):
            ext = ".webm"
        key = f"{uuid.uuid4().hex}{ext}"
        target = (self.base_dir / key).resolve()
        if target.parent != self.base_dir:
            raise ValueError("Invalid temp audio path")
        target.write_bytes(data)
        return key

    def resolve_path(self, key: str) -> Path:
        safe_name = Path(key).name
        target = (self.base_dir / safe_name).resolve()
        if target.parent != self.base_dir:
            raise ValueError("Invalid temp audio key")
        return target

    def delete(self, key_or_path: str | Path) -> bool:
        try:
            path = Path(key_or_path)
            if not path.is_absolute():
                path = self.resolve_path(str(key_or_path))
            if path.exists() and path.is_file():
                os.unlink(path)
                return True
        except OSError:
            pass
        return False
