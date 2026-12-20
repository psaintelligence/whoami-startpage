from fastapi import Request, Response
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from starlette.middleware.base import BaseHTTPMiddleware

MAX_BODY_SIZE = 128 * 1024  # 128 KB


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Middleware that adds security headers to all responses.

    Minimal security for a tool that demonstrates data exfiltration.
    Headers are chosen to not interfere with the tool's educational purpose
    while providing basic protection for production deployment.
    """

    async def dispatch(self, request: Request, call_next):
        # Reject large request bodies to prevent DoS
        if request.method in ("POST", "PUT", "PATCH"):
            content_length = request.headers.get("content-length")
            if content_length:
                try:
                    if int(content_length) > MAX_BODY_SIZE:
                        from fastapi.responses import JSONResponse

                        return JSONResponse(
                            status_code=413,
                            content={"detail": "Request body too large"},
                        )
                except ValueError:
                    pass  # Invalid content-length, continue

        response = await call_next(request)

        # Basic security headers that don't interfere with data collection demonstrations
        response.headers["X-Content-Type-Options"] = "nosniff"
        # Discourage search engine indexing (educational tool, not for public search)
        response.headers["X-Robots-Tag"] = "noindex, nofollow, nosnippet, noarchive"

        # Allow framing for demonstration purposes (clickjacking, etc.)
        # response.headers["X-Frame-Options"] = "DENY"

        # Allow referrer leakage for demonstration
        # response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"

        # Don't restrict browser APIs needed for fingerprinting
        # response.headers["Permissions-Policy"] = ("camera=(), microphone=(), geolocation=(), payment=(), interest-cohort=()")

        # Allow cross-origin communication for demonstration
        # response.headers["Cross-Origin-Opener-Policy"] = "same-origin"

        # response.headers["X-Permitted-Cross-Domain-Policies"] = "none"
        # response.headers["X-DNS-Prefetch-Control"] = "off"
        # Cross-Origin-Embedder-Policy omitted to allow external images for XS‑Leak

        # Minimal CSP: allow what the tool needs, block obvious malicious content
        # Use wildcards for login detection domains to avoid fingerprinting
        csp = (
            "default-src 'self'; "
            "script-src 'self'; "
            "style-src 'self'; "
            "img-src 'self' data: https://accounts.google.com https://www.google.com https://login.live.com https://www.bing.com https://www.facebook.com https://static.xx.fbcdn.net https://twitter.com https://abs.twimg.com https://my.telegram.org https://slack.com https://zoom.us https://github.com https://www.amazon.com https://www.reddit.com https://www.redditstatic.com https://www.dropbox.com https://www.linkedin.com https://www.instagram.com https://www.pinterest.com https://open.spotify.com https://accounts.spotify.com https://www.paypal.com; "
            "connect-src 'self'; "
            # Allow framing for demonstration
            # "frame-ancestors 'none'; "
            "base-uri 'self'; "
            "form-action 'self'; "
            # "upgrade-insecure-requests; "
            # "block-all-mixed-content;"
        )
        response.headers["Content-Security-Policy"] = csp

        # HSTS would force HTTPS; site should be HTTPS anyway but we don't enforce
        # response.headers["Strict-Transport-Security"] = ("max-age=31536000; includeSubDomains")

        return response
