from fastapi.responses import JSONResponse
from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.lib.xsleak_targets import csp_img_sources

MAX_BODY_SIZE = 128 * 1024  # 128 KB

_BODY_METHODS = frozenset({"POST", "PUT", "PATCH"})

_CSP = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self'; "
    f"img-src 'self' data: {csp_img_sources()}; "
    "connect-src 'self'; "
    "object-src 'none'; "
    "base-uri 'self'; "
    "form-action 'self';"
)


class SecurityHeadersMiddleware:
    """ASGI middleware enforcing a true streaming body-size cap and security headers.

    Security headers are intentionally calibrated for an educational demo that
    observes fingerprinting, referrer leakage, and XS-Leaks while still blocking
    unsafe inline scripts/styles, MIME sniffing, and oversized request bodies.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers["X-Content-Type-Options"] = "nosniff"
                headers["X-Robots-Tag"] = "noindex, nofollow, nosnippet, noarchive"
                headers["Content-Security-Policy"] = _CSP
            await send(message)

        method = scope.get("method", "")
        if method in _BODY_METHODS:
            # Fast-path check on all Content-Length headers before reading any chunks
            for header_name, header_value in scope.get("headers", ()):
                if header_name.lower() == b"content-length":
                    try:
                        if int(header_value.decode("latin-1")) > MAX_BODY_SIZE:
                            response = JSONResponse(
                                status_code=413,
                                content={"detail": "Request body too large"},
                            )
                            await response(scope, receive, send_with_headers)
                            return
                    except ValueError:
                        pass

            # Stream and cap the actual body bytes (catches chunked transfer or spoofed Content-Length)
            chunks: list[bytes] = []
            bytes_received = 0
            while True:
                message = await receive()
                msg_type = message["type"]
                if msg_type == "http.disconnect":
                    return
                if msg_type != "http.request":
                    continue
                chunk = message.get("body", b"")
                bytes_received += len(chunk)
                if bytes_received > MAX_BODY_SIZE:
                    response = JSONResponse(
                        status_code=413,
                        content={"detail": "Request body too large"},
                    )
                    await response(scope, receive, send_with_headers)
                    return
                chunks.append(chunk)
                if not message.get("more_body", False):
                    break

            body_bytes = b"".join(chunks)
            body_sent = False

            async def replay_receive() -> Message:
                nonlocal body_sent
                if not body_sent:
                    body_sent = True
                    return {"type": "http.request", "body": body_bytes, "more_body": False}
                return await receive()

            await self.app(scope, replay_receive, send_with_headers)
            return

        await self.app(scope, receive, send_with_headers)
