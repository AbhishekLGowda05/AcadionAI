"""
Body Size Limit Middleware
==========================
Enforces a hard cap on inbound HTTP request bodies to prevent memory
exhaustion and CPU-intensive denial-of-service attacks.

Two-phase enforcement strategy
-------------------------------
Phase 1 – Content-Length header pre-check (zero-read overhead):
    If the client declares a Content-Length that already exceeds the limit,
    the request is rejected immediately before any body bytes are read.

Phase 2 – Streaming body guard (no Content-Length or chunked transfer):
    A ``receive`` wrapper accumulates running totals across every
    ``http.request`` ASGI message.  The first chunk that pushes the total
    over the limit triggers an immediate 413 response through the ASGI
    ``send`` callable and replaces subsequent ``receive`` calls with a
    sentinel ``http.disconnect`` message so downstream middleware / handlers
    never see the oversized payload.

Why not raise HTTPException from the receive wrapper?
------------------------------------------------------
``HTTPException`` is a Starlette/FastAPI concept processed by the exception
handler layer, which is *inside* the middleware stack.  Raising from a raw
ASGI ``receive`` callable bypasses that layer entirely and can leave the
connection in an undefined state.  Sending the response via ``send``
directly is the correct ASGI-native approach.

Configuration
-------------
Pass ``max_body_bytes`` to ``BodySizeLimitMiddleware`` at registration time.
The default is 10 MB, which suits most JSON API workloads.  File-upload
routes should be handled behind a dedicated upload endpoint with its own
higher limit rather than raising the global default.
"""

from __future__ import annotations

import json
import logging
from typing import Final

from starlette.datastructures import Headers
from starlette.types import ASGIApp, Message, Receive, Scope, Send

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

#: Default maximum allowed request body size (10 MiB).
DEFAULT_MAX_BODY_BYTES: Final[int] = 10 * 1024 * 1024  # 10 MiB

#: HTTP methods that MUST NOT carry a request body per RFC 9110 §9.3.
_NO_BODY_METHODS: Final[frozenset[str]] = frozenset({"GET", "HEAD", "OPTIONS", "TRACE", "CONNECT"})

#: Pre-serialised 413 response body (bytes, reused across requests).
_413_BODY: Final[bytes] = json.dumps(
    {
        "error": "PAYLOAD_TOO_LARGE",
        "message": "Request body exceeds the maximum allowed size",
        "status_code": 413,
    }
).encode()

#: Sentinel ASGI message returned after the connection has been aborted.
_DISCONNECT_MESSAGE: Final[Message] = {"type": "http.disconnect"}


# ---------------------------------------------------------------------------
# Middleware
# ---------------------------------------------------------------------------


class BodySizeLimitMiddleware:
    """
    Pure-ASGI middleware that rejects requests whose body exceeds
    *max_body_bytes*.

    Registration (FastAPI / Starlette)::

        app.add_middleware(BodySizeLimitMiddleware, max_body_bytes=10 * 1024 * 1024)

    The middleware must be the **outermost** layer (i.e. added *last* with
    ``add_middleware``) so that oversized payloads are rejected before any
    other middleware reads the body.
    """

    def __init__(
        self,
        app: ASGIApp,
        max_body_bytes: int = DEFAULT_MAX_BODY_BYTES,
    ) -> None:
        if max_body_bytes <= 0:
            raise ValueError(f"max_body_bytes must be a positive integer, got {max_body_bytes}")
        self.app = app
        self.max_body_bytes = max_body_bytes

    # ------------------------------------------------------------------
    # ASGI interface
    # ------------------------------------------------------------------

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        # Only intercept HTTP connections; pass WebSocket / lifespan through.
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        method: str = scope.get("method", "GET").upper()

        # Methods that must not carry a body — skip the size check entirely.
        if method in _NO_BODY_METHODS:
            await self.app(scope, receive, send)
            return

        # ---------------------------------------------------------------
        # Phase 1: Content-Length pre-check (no body read required)
        # ---------------------------------------------------------------
        headers = Headers(scope=scope)
        content_length_header = headers.get("content-length")
        if content_length_header is not None:
            try:
                declared_size = int(content_length_header)
            except ValueError:
                # Malformed Content-Length — let downstream handle it.
                declared_size = 0

            if declared_size > self.max_body_bytes:
                logger.warning(
                    "Request rejected: Content-Length %d exceeds limit %d "
                    "[method=%s path=%s]",
                    declared_size,
                    self.max_body_bytes,
                    method,
                    scope.get("path", ""),
                )
                await self._send_413(send)
                return

        # ---------------------------------------------------------------
        # Phase 2: Streaming guard for chunked / no Content-Length bodies
        # ---------------------------------------------------------------
        state = _StreamState()

        async def guarded_receive() -> Message:
            # Once we've already aborted, downstream gets a disconnect signal.
            if state.aborted:
                return _DISCONNECT_MESSAGE

            message: Message = await receive()

            if message["type"] == "http.request":
                chunk: bytes = message.get("body", b"")
                state.total += len(chunk)

                if state.total > self.max_body_bytes:
                    state.aborted = True
                    logger.warning(
                        "Request rejected mid-stream: accumulated %d bytes exceeds limit %d "
                        "[method=%s path=%s]",
                        state.total,
                        self.max_body_bytes,
                        method,
                        scope.get("path", ""),
                    )
                    # We cannot raise here (raw ASGI); send 413 then return
                    # disconnect so the caller stops reading.
                    await self._send_413(send)
                    return _DISCONNECT_MESSAGE

            return message

        await self.app(scope, guarded_receive, send)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    async def _send_413(send: Send) -> None:
        """
        Write a minimal, well-formed HTTP 413 response directly to the
        ASGI ``send`` callable.

        This is the correct ASGI-native way to short-circuit a request
        without raising an exception through the middleware stack.
        """
        await send(
            {
                "type": "http.response.start",
                "status": 413,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(_413_BODY)).encode()),
                    (b"connection", b"close"),
                ],
            }
        )
        await send(
            {
                "type": "http.response.body",
                "body": _413_BODY,
                "more_body": False,
            }
        )


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


class _StreamState:
    """Mutable accumulator shared between the closure and the middleware."""

    __slots__ = ("total", "aborted")

    def __init__(self) -> None:
        self.total: int = 0
        self.aborted: bool = False
