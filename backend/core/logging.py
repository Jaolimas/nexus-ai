import json
import logging
import re
import sys
from datetime import UTC, datetime
from typing import Any

from backend.core.context import correlation_id

REDACTED = "[REDACTED]"
_SENSITIVE_KEY = re.compile(
    r"passw|secret|token(?!s)|authorization|cookie|api[_-]?key|credential|encryption[_-]?key", re.I
)
_SENSITIVE_TEXT = [
    (re.compile(r"(\w+://[^:/\s@]*:)[^@\s]+(@)"), rf"\1{REDACTED}\2"),
    (re.compile(r"(?i)\b(bearer\s+)[\w\-.~+/=]+"), rf"\1{REDACTED}"),
    (re.compile(r"\b(sk-)[\w\-]{8,}"), rf"\1{REDACTED}"),
    (
        re.compile(
            r"(?i)\b([\w-]*(?:password|secret|token(?!s)|api[_-]?key)[\w-]*\s*[=:]\s*)[^\s,;&]+"
        ),
        rf"\1{REDACTED}",
    ),
]
_STANDARD_FIELDS = set(vars(logging.makeLogRecord({}))) | {
    "message",
    "asctime",
    "taskName",
    "color_message",
}


def redact(value: Any) -> Any:
    """Remove segredos de estruturas aninhadas antes de gravar em log ou auditoria."""
    if isinstance(value, dict):
        return {
            key: REDACTED if _SENSITIVE_KEY.search(str(key)) else redact(item)
            for key, item in value.items()
        }
    if isinstance(value, list | tuple):
        return [redact(item) for item in value]
    if isinstance(value, str):
        for pattern, replacement in _SENSITIVE_TEXT:
            value = pattern.sub(replacement, value)
    return value


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        current = correlation_id.get()
        payload: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname.lower(),
            "logger": record.name,
            "message": record.getMessage(),
            "correlation_id": str(current) if current else None,
        }
        payload.update({k: v for k, v in vars(record).items() if k not in _STANDARD_FIELDS})
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(redact(payload), default=str)


def configure_logging() -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    logging.basicConfig(level=logging.INFO, handlers=[handler], force=True)
    for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        logger = logging.getLogger(name)
        logger.handlers = []
        logger.propagate = name != "uvicorn.access"
