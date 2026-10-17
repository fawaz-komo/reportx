"""Pure-ASGI middleware: request ids, access logging, body-size limits and security headers."""

from __future__ import annotations

import json
import logging
import time
import uuid

from starlette.types import ASGIApp, Message, Receive, Scope, Send

logger = logging.getLogger("reportx.access")

DOC_PATHS = ("/docs", "/redoc", "/openapi.json")
DEFAULT_BODY_LIMIT = 5 * 1024 * 1024  # JSON / form bodies other than file uploads
# Largest scanner export accepted by /imports (see services/scanner_import.MAX_BYTES), plus multipart overhead.
IMPORT_BODY_LIMIT = 26 * 1024 * 1024


class BodyTooLarge(Exception):
    pass


class RequestContextMiddleware:
    def __init__(self, app: ASGIApp, *, upload_limit_bytes: int, upload_path_suffix: str = "/evidence"):
        self.app = app
        self.upload_limit = upload_limit_bytes + 1024 * 1024  # allow for multipart overhead
        self.upload_suffix = upload_path_suffix

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request_id = uuid.uuid4().hex
        scope.setdefault("state", {})["request_id"] = request_id
        method = scope["method"]
        path = scope["path"]
        is_upload = method == "POST" and path.rstrip("/").endswith(self.upload_suffix)
        is_import = method == "POST" and "/imports/" in path
        limit = self.upload_limit if is_upload else IMPORT_BODY_LIMIT if is_import else DEFAULT_BODY_LIMIT
        started = time.perf_counter()
        status_code = 500
        response_started = False

        headers = dict(scope.get("headers", []))
        declared = headers.get(b"content-length")
        if declared and declared.isdigit() and int(declared) > limit:
            await self._too_large(send, request_id)
            self._log(method, path, 413, started, request_id, scope)
            return

        received = 0

        async def limited_receive() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > limit:
                    raise BodyTooLarge()
            return message

        async def send_wrapper(message: Message) -> None:
            nonlocal status_code, response_started
            if message["type"] == "http.response.start":
                response_started = True
                status_code = message["status"]
                raw = list(message.get("headers", []))
                existing = {k.lower() for k, _ in raw}
                extra = {
                    b"x-request-id": request_id.encode(),
                    b"x-content-type-options": b"nosniff",
                    b"x-frame-options": b"DENY",
                    b"referrer-policy": b"no-referrer",
                }
                if not path.startswith(DOC_PATHS):
                    extra.setdefault(b"content-security-policy", b"default-src 'none'; frame-ancestors 'none'")
                    extra.setdefault(b"cache-control", b"no-store")
                for key, value in extra.items():
                    if key not in existing:
                        raw.append((key, value))
                message["headers"] = raw
            await send(message)

        try:
            await self.app(scope, limited_receive, send_wrapper)
        except BodyTooLarge:
            if not response_started:
                status_code = 413
                await self._too_large(send, request_id)
            else:  # pragma: no cover
                raise
        finally:
            self._log(method, path, status_code, started, request_id, scope)

    async def _too_large(self, send: Send, request_id: str) -> None:
        body = json.dumps(
            {
                "error": {
                    "code": "payload_too_large",
                    "message": "The request body is too large.",
                    "details": [],
                    "request_id": request_id,
                }
            }
        ).encode()
        await send(
            {
                "type": "http.response.start",
                "status": 413,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(body)).encode()),
                    (b"x-request-id", request_id.encode()),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})

    @staticmethod
    def _log(method: str, path: str, status_code: int, started: float, request_id: str, scope: Scope) -> None:
        state = scope.get("state", {})
        logger.info(
            "request",
            extra={
                "method": method,
                "path": path,
                "status": status_code,
                "duration_ms": round((time.perf_counter() - started) * 1000, 1),
                "request_id": request_id,
                "user_id": state.get("user_id"),
            },
        )
