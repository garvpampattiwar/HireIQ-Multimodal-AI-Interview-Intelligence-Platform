import logging
import shutil
import uuid
from dataclasses import dataclass
from pathlib import Path

from pydub import AudioSegment

from app.core.config import get_settings

logger = logging.getLogger(__name__)


@dataclass
class NormalizedAudio:
    normalized_path: Path
    chunk_paths: list[Path]
    duration_sec: float


def check_ffmpeg_available() -> bool:
    return shutil.which("ffmpeg") is not None


def normalize_and_chunk_audio(
    input_path: Path,
    *,
    chunk_duration_ms: int | None = None,
    work_dir: Path | None = None,
) -> NormalizedAudio:
    """
    Convert uploaded browser audio (webm/ogg/m4a/wav/mp3) to Whisper-optimal
    16kHz mono 16-bit PCM WAV, apply peak normalization, and split into
    bounded chunks for reliable long-audio transcription.
    """
    settings = get_settings()
    chunk_ms = chunk_duration_ms or settings.audio_chunk_duration_ms
    target_dir = work_dir or input_path.parent
    target_dir.mkdir(parents=True, exist_ok=True)

    ext = input_path.suffix.lstrip(".").lower() or None
    if ext == "wav":
        audio = AudioSegment.from_wav(str(input_path))
    else:
        if not check_ffmpeg_available():
            raise RuntimeError(
                "FFmpeg is required on PATH to decode non-WAV audio formats (webm/ogg/mp3/m4a)"
            )
        audio = AudioSegment.from_file(str(input_path), format=ext)

    # Standardize to 16kHz mono 16-bit PCM + gentle headroom normalization
    audio = audio.set_frame_rate(16000).set_channels(1).set_sample_width(2)
    if audio.max_dBFS != float("-inf"):
        gain = min(15.0, -1.0 - audio.max_dBFS)
        audio = audio.apply_gain(gain)

    duration_sec = round(len(audio) / 1000.0, 3)
    prefix = uuid.uuid4().hex
    normalized_path = target_dir / f"{prefix}_norm.wav"
    audio.export(str(normalized_path), format="wav")

    chunk_paths: list[Path] = []
    if len(audio) <= chunk_ms:
        chunk_paths.append(normalized_path)
    else:
        for idx, start_ms in enumerate(range(0, len(audio), chunk_ms)):
            chunk = audio[start_ms : start_ms + chunk_ms]
            chunk_path = target_dir / f"{prefix}_chunk_{idx:03d}.wav"
            chunk.export(str(chunk_path), format="wav")
            chunk_paths.append(chunk_path)

    logger.info(
        "Audio normalized duration_sec=%.2f chunks=%d",
        duration_sec,
        len(chunk_paths),
    )
    return NormalizedAudio(
        normalized_path=normalized_path,
        chunk_paths=chunk_paths,
        duration_sec=duration_sec,
    )
