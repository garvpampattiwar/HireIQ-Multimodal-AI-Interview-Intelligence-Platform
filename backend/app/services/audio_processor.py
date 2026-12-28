import logging
import os
import shutil
import subprocess
import uuid
from dataclasses import dataclass
from pathlib import Path

from pydub import AudioSegment

from app.core.config import get_settings

logger = logging.getLogger(__name__)


def ensure_ffmpeg_on_path() -> str | None:
    """
    Locate FFmpeg on system PATH; if missing (e.g. local Windows dev without global FFmpeg),
    fall back to the bundled binary from imageio-ffmpeg and wire it into PATH & PyDub.
    """
    found = shutil.which("ffmpeg")
    if found:
        return found
    try:
        import imageio_ffmpeg  # type: ignore

        exe_path = imageio_ffmpeg.get_ffmpeg_exe()
        if exe_path and Path(exe_path).exists():
            exe_name = "ffmpeg.exe" if os.name == "nt" else "ffmpeg"
            ffmpeg_dir = str(Path(exe_path).parent)
            alias_path = Path(ffmpeg_dir) / exe_name
            if not alias_path.exists():
                try:
                    shutil.copy2(exe_path, alias_path)
                except OSError:
                    import tempfile

                    fallback_dir = Path(tempfile.gettempdir()) / "hireiq_ffmpeg"
                    fallback_dir.mkdir(parents=True, exist_ok=True)
                    alias_path = fallback_dir / exe_name
                    if not alias_path.exists():
                        shutil.copy2(exe_path, alias_path)
                    ffmpeg_dir = str(fallback_dir)
            if ffmpeg_dir not in os.environ.get("PATH", ""):
                os.environ["PATH"] = ffmpeg_dir + os.pathsep + os.environ.get("PATH", "")
            AudioSegment.converter = str(alias_path if alias_path.exists() else exe_path)
            return AudioSegment.converter
    except ImportError:
        pass
    return None


@dataclass
class NormalizedAudio:
    normalized_path: Path
    chunk_paths: list[Path]
    duration_sec: float


def check_ffmpeg_available() -> bool:
    return ensure_ffmpeg_on_path() is not None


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

    ext = input_path.suffix.lstrip(".").lower() or ""
    prefix = uuid.uuid4().hex
    normalized_path = target_dir / f"{prefix}_norm.wav"

    if ext == "wav":
        audio = AudioSegment.from_wav(str(input_path))
    else:
        ffmpeg_bin = ensure_ffmpeg_on_path()
        if not ffmpeg_bin:
            raise RuntimeError(
                "FFmpeg is required on PATH to decode non-WAV audio formats (webm/ogg/mp3/m4a)"
            )
        # Decode directly via FFmpeg to 16kHz mono 16-bit PCM WAV (avoids ffprobe dependency!)
        decoded_tmp = target_dir / f"{prefix}_decoded.wav"
        cmd = [
            ffmpeg_bin,
            "-y",
            "-loglevel",
            "error",
            "-i",
            str(input_path),
            "-vn",
            "-ac",
            "1",
            "-ar",
            "16000",
            "-sample_fmt",
            "s16",
            str(decoded_tmp),
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if proc.returncode != 0 or not decoded_tmp.exists():
            raise RuntimeError(f"FFmpeg decode failed: {(proc.stderr or 'unknown error')[:200]}")
        try:
            audio = AudioSegment.from_wav(str(decoded_tmp))
        finally:
            decoded_tmp.unlink(missing_ok=True)

    # Standardize to 16kHz mono 16-bit PCM + gentle headroom normalization
    audio = audio.set_frame_rate(16000).set_channels(1).set_sample_width(2)
    if audio.max_dBFS != float("-inf"):
        gain = min(15.0, -1.0 - audio.max_dBFS)
        audio = audio.apply_gain(gain)

    duration_sec = round(len(audio) / 1000.0, 3)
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
