import logging
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.core.config import get_settings
from app.services.audio_processor import ensure_ffmpeg_on_path

logger = logging.getLogger(__name__)

# Loaded once per worker process (never per HTTP/task request)
_WHISPER_MODEL: Any | None = None
_WHISPER_MODEL_NAME: str | None = None
_WHISPER_DEVICE: str | None = None


@dataclass
class TranscriptionResult:
    text: str
    segments: list[dict[str, Any]]
    language: str
    model_name: str
    device: str
    latency_ms: int


def _resolve_device(configured: str) -> str:
    if configured in {"cpu", "cuda"}:
        return configured
    try:
        import torch  # type: ignore

        return "cuda" if torch.cuda.is_available() else "cpu"
    except ImportError:
        return "cpu"


def load_whisper_model() -> Any:
    """Load configured open-source Whisper model once per worker process."""
    global _WHISPER_MODEL, _WHISPER_MODEL_NAME, _WHISPER_DEVICE
    settings = get_settings()
    model_name = settings.whisper_model
    device = _resolve_device(settings.whisper_device)

    if _WHISPER_MODEL is not None and _WHISPER_MODEL_NAME == model_name and _WHISPER_DEVICE == device:
        return _WHISPER_MODEL

    import whisper  # type: ignore

    started = time.perf_counter()
    _WHISPER_MODEL = whisper.load_model(model_name, device=device)
    _WHISPER_MODEL_NAME = model_name
    _WHISPER_DEVICE = device
    logger.info(
        "Loaded Whisper model=%s device=%s load_ms=%d",
        model_name,
        device,
        int((time.perf_counter() - started) * 1000),
    )
    return _WHISPER_MODEL


def transcribe_chunks(chunk_paths: list[Path], chunk_duration_ms: int | None = None) -> TranscriptionResult:
    """
    Transcribe one or more normalized WAV chunks with Whisper and merge
    timestamped segments with offset adjustment.
    """
    settings = get_settings()
    ensure_ffmpeg_on_path()
    model = load_whisper_model()
    chunk_offset_sec = (chunk_duration_ms or settings.audio_chunk_duration_ms) / 1000.0
    use_fp16 = (_WHISPER_DEVICE == "cuda")

    started = time.perf_counter()
    full_texts: list[str] = []
    merged_segments: list[dict[str, Any]] = []
    detected_lang = settings.whisper_language

    for idx, chunk_path in enumerate(chunk_paths):
        result = model.transcribe(
            str(chunk_path),
            language=settings.whisper_language or None,
            fp16=use_fp16,
            verbose=False,
        )
        detected_lang = result.get("language") or detected_lang
        chunk_text = (result.get("text") or "").strip()
        if chunk_text:
            full_texts.append(chunk_text)

        offset = idx * chunk_offset_sec
        for seg in result.get("segments") or []:
            merged_segments.append(
                {
                    "start": round(float(seg.get("start", 0.0)) + offset, 2),
                    "end": round(float(seg.get("end", 0.0)) + offset, 2),
                    "text": (seg.get("text") or "").strip(),
                }
            )

    latency_ms = int((time.perf_counter() - started) * 1000)
    # Never log transcript contents to stdout!
    logger.info(
        "Whisper transcription complete chunks=%d segments=%d latency_ms=%d model=%s",
        len(chunk_paths),
        len(merged_segments),
        latency_ms,
        _WHISPER_MODEL_NAME,
    )
    return TranscriptionResult(
        text=" ".join(full_texts).strip(),
        segments=merged_segments,
        language=detected_lang,
        model_name=_WHISPER_MODEL_NAME or settings.whisper_model,
        device=_WHISPER_DEVICE or "cpu",
        latency_ms=latency_ms,
    )
