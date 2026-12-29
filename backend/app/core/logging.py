"""Centralized logging setup for the DIPN Invest backend.

One format, one place to tune levels, and a per-request correlation ID so a
single KYC submit (or any HTTP call) can be traced end-to-end across the
router, services, and background tasks.

Wire-up (main.py):

    from app.core.logging import setup_logging, RequestContextMiddleware
    setup_logging()
    app.add_middleware(RequestContextMiddleware)

Per-module usage:

    import logging
    from app.core.logging import log_event

    logger = logging.getLogger(__name__)
    log_event(logger, "info", "kyc.submit_rejected",
              user_id=uid, reason="invalid_doc_type")
"""
from __future__ import annotations

import logging
import os
import time
import uuid
from contextvars import ContextVar
from typing import Any

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

# Defaults to "-" so logs emitted outside an HTTP request (startup, background
# loops, CLI scripts) still format cleanly instead of crashing the formatter.
request_id_var: ContextVar[str] = ContextVar("request_id", default="-")

_LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s [rid=%(request_id)s] %(message)s"


class _RequestIdFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_var.get()
        return True


def setup_logging() -> None:
    """Configure the root logger. Idempotent — handlers are reset on each call
    so uvicorn --reload doesn't double up output."""
    level_name = os.environ.get("LOG_LEVEL", "INFO").upper()

    root = logging.getLogger()
    for h in list(root.handlers):
        root.removeHandler(h)

    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter(_LOG_FORMAT))
    handler.addFilter(_RequestIdFilter())
    root.addHandler(handler)
    root.setLevel("INFO")

    # Our packages follow LOG_LEVEL; keep noisy third-party libs at INFO so
    # DEBUG mode doesn't drown out signal.
    logging.getLogger("app").setLevel(level_name)
    logging.getLogger("notifications").setLevel(level_name)


def log_event(logger: logging.Logger, level: str, event: str, **fields: Any) -> None:
    """Emit a structured line: `event=<name> k=v k=v ...`.

    Filters in Railway/Render then key off `event=kyc.` for all KYC traffic,
    or `event=kyc.submit_rejected reason=` to find specific failure modes.
    Mask sensitive values (CNP, tokens) before passing them in.
    """
    parts = [f"event={event}"]
    for k, v in fields.items():
        s = "-" if v is None else str(v)
        if " " in s or "=" in s:
            s = '"' + s.replace('"', '\\"') + '"'
        parts.append(f"{k}={s}")
    logger.log(getattr(logging, level.upper()), " ".join(parts))


class RequestContextMiddleware(BaseHTTPMiddleware):
    """Sets request_id on the contextvar and emits one `app.access` line per
    request with method, path, status, duration_ms, and user_id.

    Reads or generates `X-Request-ID` and echoes it back on the response so a
    frontend bug report (or a test client) can be matched against backend logs.
    """

    _logger = logging.getLogger("app.access")

    async def dispatch(self, request: Request, call_next):
        rid = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:12]
        token = request_id_var.set(rid)
        start = time.perf_counter()
        status_code = 500
        try:
            response: Response = await call_next(request)
            status_code = response.status_code
            response.headers["X-Request-ID"] = rid
            return response
        finally:
            duration_ms = round((time.perf_counter() - start) * 1000, 1)
            log_event(
                self._logger,
                "info",
                "http.request",
                method=request.method,
                path=request.url.path,
                status=status_code,
                duration_ms=duration_ms,
                user_id=getattr(request.state, "user_id", None),
            )
            request_id_var.reset(token)
