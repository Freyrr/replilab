"""Log JSON su stdout, con i dati sensibili oscurati prima della scrittura."""

import json
import logging
import re
import sys
from datetime import UTC, datetime

REDACTED = "[REDACTED]"

_HEADERS = re.compile(
    r"(?i)\b((?:proxy-)?authorization|set-cookie|cookie)\b([\"']?\s*[:=]\s*)[^\r\n]+"
)
_SECRET_NAME = r"[\w-]*(?:password|passwd|secret|token|api[_-]?key|session[_-]?id)[\w-]*"  # noqa: S105
_ASSIGNMENTS = re.compile(rf"(?i)({_SECRET_NAME}[\"']?\s*[:=]\s*)(\"[^\"]*\"|'[^']*'|[^\s&,;}}]+)")
_URL_PASSWORD = re.compile(r"(://[^:/\s@]*:)[^@\s/]+@")
_SENSITIVE_KEY = re.compile(rf"(?i)^(?:{_SECRET_NAME}|(?:proxy-)?authorization|(?:set-)?cookie)$")
_STANDARD_FIELDS = set(logging.makeLogRecord({}).__dict__) | {"message", "asctime", "color_message"}


def redact(text: str) -> str:
    text = _HEADERS.sub(rf"\1\2{REDACTED}", text)
    text = _ASSIGNMENTS.sub(rf"\1{REDACTED}", text)
    return _URL_PASSWORD.sub(rf"\1{REDACTED}@", text)


def _redact_value(value: object) -> object:
    if isinstance(value, dict):
        return {
            str(k): REDACTED if _SENSITIVE_KEY.match(str(k)) else _redact_value(v)
            for k, v in value.items()
        }
    if isinstance(value, list | tuple | set):
        return [_redact_value(item) for item in value]
    if value is None or isinstance(value, bool | int | float):
        return value
    return redact(str(value))


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            "timestamp": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": redact(record.getMessage()),
        }
        extra = {k: v for k, v in record.__dict__.items() if k not in _STANDARD_FIELDS}
        if extra:
            payload["extra"] = _redact_value(extra)
        if record.exc_info:
            payload["exception"] = redact(self.formatException(record.exc_info))
        return json.dumps(payload, ensure_ascii=False)


def configure_logging(level: str) -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    logging.basicConfig(level=level, handlers=[handler], force=True)
