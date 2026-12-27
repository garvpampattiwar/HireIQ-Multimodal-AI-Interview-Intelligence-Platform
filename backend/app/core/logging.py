import json
import logging
import re
import sys
from datetime import datetime, timezone
from typing import Any

from app.core.config import get_settings

# Defensive redaction so candidate transcripts, bearer tokens, or API keys never hit stdout logs.
_SENSITIVE_KEY_PATTERNS = re.compile(
    r"(transcript|candidate_transcript|authorization|api[_-]?key|password|secret|token|cookie)",
    re.IGNORECASE,
)
_BEARER_PATTERN = re.compile(r"(Bearer\s+)[A-Za-z0-9._\-]+", re.IGNORECASE)
_API_KEY_PATTERN = re.compile(r"(sk-[A-Za-z0-9_\-]{12,}|AIza[0-9A-Za-z_\-]{20,})")


def redact_text(value: str) -> str:
    text = _BEARER_PATTERN.sub(r"\1[REDACTED]", value)
    text = _API_KEY_PATTERN.sub("[REDACTED_KEY]", text)
    return text


def redact_mapping(data: dict[str, Any]) -> dict[str, Any]:
    sanitized: dict[str, Any] = {}
    for k, v in data.items():
        if _SENSITIVE_KEY_PATTERNS.search(str(k)):
            sanitized[k] = "[REDACTED]"
        elif isinstance(v, dict):
            sanitized[k] = redact_mapping(v)
        elif isinstance(v, str):
            sanitized[k] = redact_text(v)
        else:
            sanitized[k] = v
    return sanitized


class ProductionSafeJsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": redact_text(record.getMessage()),
        }
        if hasattr(record, "extra_fields") and isinstance(record.extra_fields, dict):
            payload["meta"] = redact_mapping(record.extra_fields)
        if record.exc_info and record.exc_info[0] is not None:
            payload["exception"] = redact_text(self.formatException(record.exc_info))
        return json.dumps(payload, default=str)


def configure_logging() -> None:
    settings = get_settings()
    root = logging.getLogger()
    root.setLevel(logging.INFO if not settings.debug else logging.DEBUG)

    handler = logging.StreamHandler(sys.stdout)
    if settings.is_production:
        handler.setFormatter(ProductionSafeJsonFormatter())
    else:
        handler.setFormatter(
            logging.Formatter("%(asctime)s | %(levelname)s | %(name)s | %(message)s")
        )
    root.handlers = [handler]

    # Quiet noisy third-party loggers that might echo request payloads
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
