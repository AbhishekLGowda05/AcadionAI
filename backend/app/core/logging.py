"""
Structured Logging Configuration — The Detective's Notebook

Features:
  • JSON-formatted logs for production (Render log aggregation / Sentry)
  • Human-readable console logs for local development
  • Automatic context injection via ``contextvars`` (school_id, user_id, request_id)
  • Sensitive-data masking helpers (email, phone, Aadhaar, credit card)
  • Per-module loggers (app, app.security, app.audit, app.ai, app.payment)
  • Sentry integration for ERROR+ levels

Usage:
    from app.core.logging import get_logger, set_request_context, clear_request_context

    logger = get_logger(__name__)
    logger.info("Processing timetable generation", extra={"students": 42})
"""

from __future__ import annotations

import logging
import re
import sys
from contextvars import ContextVar
from typing import Any

import orjson

# ======================================================================
# Context Variables (thread/async-safe per-request state)
# ======================================================================

_school_id_ctx: ContextVar[str] = ContextVar("school_id", default="")
_user_id_ctx: ContextVar[str] = ContextVar("user_id", default="")
_request_id_ctx: ContextVar[str] = ContextVar("request_id", default="")


def set_request_context(
    *,
    school_id: str = "",
    user_id: str = "",
    request_id: str = "",
) -> None:
    """
    Populate context variables at the start of a request.

    Called by middleware — developers never need to call this manually.
    All subsequent log entries within the same async context automatically
    include these values.
    """
    if school_id:
        _school_id_ctx.set(school_id)
    if user_id:
        _user_id_ctx.set(user_id)
    if request_id:
        _request_id_ctx.set(request_id)


def clear_request_context() -> None:
    """Reset context variables at the end of a request."""
    _school_id_ctx.set("")
    _user_id_ctx.set("")
    _request_id_ctx.set("")


def get_school_id_ctx() -> str:
    return _school_id_ctx.get()


def get_user_id_ctx() -> str:
    return _user_id_ctx.get()


def get_request_id_ctx() -> str:
    return _request_id_ctx.get()


# ======================================================================
# Custom JSON Formatter
# ======================================================================

class JSONFormatter(logging.Formatter):
    """
    Emit every log record as a single-line JSON object.

    Fields:
        timestamp, level, message, module, function, line,
        school_id, user_id, request_id, exception (if any),
        plus any extra fields passed to the logger.
    """

    def format(self, record: logging.LogRecord) -> str:  # noqa: A003
        log_entry: dict[str, Any] = {
            "timestamp": self.formatTime(record, self.datefmt or "%Y-%m-%dT%H:%M:%S") + "Z",
            "level": record.levelname,
            "message": record.getMessage(),
            "module": record.module,
            "function": record.funcName,
            "line": record.lineno,
            "school_id": _school_id_ctx.get(),
            "user_id": _user_id_ctx.get(),
            "request_id": _request_id_ctx.get(),
        }

        # Attach exception traceback if present
        if record.exc_info and record.exc_info[0] is not None:
            log_entry["exception"] = self.formatException(record.exc_info)

        # Merge any extra keys the caller passed (e.g. logger.info("x", extra={...}))
        for key, value in record.__dict__.items():
            if key not in {
                "name", "msg", "args", "created", "relativeCreated",
                "exc_info", "exc_text", "stack_info", "lineno", "funcName",
                "levelno", "levelname", "pathname", "filename", "module",
                "thread", "threadName", "process", "processName", "message",
                "msecs", "taskName",
            }:
                log_entry[key] = value

        return orjson.dumps(log_entry).decode()


# ======================================================================
# Setup Logging
# ======================================================================

_logging_configured = False


def setup_logging(*, log_level: str = "INFO", json_output: bool | None = None) -> None:
    """
    Configure the root logger.  Called once at application startup.

    Args:
        log_level: Minimum level (DEBUG in dev, INFO in prod).
        json_output: Force JSON output.  If ``None``, defaults to JSON in production.
    """
    global _logging_configured  # noqa: PLW0603
    if _logging_configured:
        return
    _logging_configured = True

    from app.core.config import settings  # deferred to avoid circular imports

    level = getattr(logging, log_level.upper(), logging.INFO)
    use_json = json_output if json_output is not None else settings.is_production

    root = logging.getLogger()
    root.setLevel(level)

    # Remove existing handlers to avoid duplicate output on reload
    root.handlers.clear()

    handler = logging.StreamHandler(sys.stdout)
    handler.setLevel(level)

    if use_json:
        handler.setFormatter(JSONFormatter())
    else:
        fmt = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
        handler.setFormatter(logging.Formatter(fmt))

    root.addHandler(handler)

    # Silence noisy third-party loggers
    for noisy in ("boto3", "botocore", "urllib3", "httpcore", "httpx", "asyncio"):
        logging.getLogger(noisy).setLevel(logging.WARNING)

    # Keep SQLAlchemy quiet unless debugging
    logging.getLogger("sqlalchemy.engine").setLevel(
        logging.DEBUG if level == logging.DEBUG else logging.WARNING,
    )


# ======================================================================
# Logger Factory
# ======================================================================

def get_logger(name: str) -> logging.Logger:
    """
    Return a named logger.  Each module should call::

        logger = get_logger(__name__)

    Args:
        name: Typically ``__name__`` of the calling module.

    Returns:
        Configured :class:`logging.Logger` instance.
    """
    return logging.getLogger(name)


# ======================================================================
# Sensitive-Data Masking Helpers
# ======================================================================

_EMAIL_RE = re.compile(r"^(.)[^@]*(@.+)$")


def mask_email(email: str) -> str:
    """Mask email: ``user@example.com`` → ``u***@example.com``."""
    m = _EMAIL_RE.match(email)
    if m:
        return f"{m.group(1)}***{m.group(2)}"
    return "***"


def mask_phone(phone: str) -> str:
    """Mask phone number showing last 4 digits: ``9876543210`` → ``***3210``."""
    digits = re.sub(r"\D", "", phone)
    if len(digits) < 4:
        return "***"
    return f"***{digits[-4:]}"


def mask_aadhaar(aadhaar: str) -> str:
    """Mask Aadhaar: ``123456789012`` → ``****9012``."""
    digits = re.sub(r"\D", "", aadhaar)
    if len(digits) < 4:
        return "****"
    return f"****{digits[-4:]}"


def mask_credit_card(card: str) -> str:
    """Mask credit card: ``4111111111111111`` → ``****1111``."""
    digits = re.sub(r"\D", "", card)
    if len(digits) < 4:
        return "****"
    return f"****{digits[-4:]}"


def mask_sensitive_data(value: str, data_type: str = "generic") -> str:
    """
    Dispatch to the appropriate masking function based on ``data_type``.

    Supported types: ``email``, ``phone``, ``aadhaar``, ``credit_card``.
    Unknown types return ``***REDACTED***``.
    """
    maskers = {
        "email": mask_email,
        "phone": mask_phone,
        "aadhaar": mask_aadhaar,
        "credit_card": mask_credit_card,
    }
    fn = maskers.get(data_type)
    if fn:
        return fn(value)
    return "***REDACTED***"


# ======================================================================
# Request Logging Helper
# ======================================================================

def log_request(
    logger: logging.Logger,
    method: str,
    path: str,
    status_code: int,
    duration_ms: float,
    **extra: Any,
) -> None:
    """
    Structured log entry specifically for HTTP requests.

    Format: ``GET /api/students - 200 OK - 45ms``
    """
    logger.info(
        "%s %s - %s - %.0fms",
        method,
        path,
        status_code,
        duration_ms,
        extra={
            "http_method": method,
            "http_path": path,
            "http_status": status_code,
            "duration_ms": round(duration_ms, 2),
            **extra,
        },
    )
