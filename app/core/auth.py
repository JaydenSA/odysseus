"""Token authentication for the ODYSSEUS HTTP API.

* ``ODYSSEUS_ADMIN_TOKEN`` set  -> every ``/api`` request needs the token as
  ``Authorization: Bearer <token>`` or ``X-ODYSSEUS-Token``.
* Token unset -> allowed only while the server is bound to a loopback address.
  Starting on a non-loopback host without a token is refused.

``/health``, ``/health/model``, ``/`` and the static ``/dashboard`` page carry no
data and stay open; ``/v1`` has its own API keys (ODYSSEUS_API_KEYS).
"""

import hmac
import json
import os

LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}
PROTECTED_PREFIXES = ("/api",)
MIN_TOKEN_LENGTH = 16


def configured_token() -> str:
    return os.getenv("ODYSSEUS_ADMIN_TOKEN", "").strip()


def assert_safe_configuration() -> None:
    """Refuse to run an unauthenticated API on a network-reachable address."""
    host = os.getenv("ODYSSEUS_HOST", "127.0.0.1").strip()
    token = configured_token()
    if token and len(token) < MIN_TOKEN_LENGTH:
        raise RuntimeError(
            f"ODYSSEUS_ADMIN_TOKEN must be at least {MIN_TOKEN_LENGTH} characters."
        )
    if not token and host not in LOOPBACK_HOSTS:
        raise RuntimeError(
            f"ODYSSEUS_HOST is {host!r} (not loopback) but ODYSSEUS_ADMIN_TOKEN is "
            "not set. Set a token (python -c 'import secrets;print(secrets.token_urlsafe(32))') "
            "or bind to 127.0.0.1."
        )


def token_matches(provided: str | None, expected: str) -> bool:
    if not provided or not expected:
        return False
    return hmac.compare_digest(provided.encode(), expected.encode())


class TokenAuthMiddleware:
    """Pure ASGI middleware (does not buffer streaming responses)."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        path = scope.get("path", "")
        expected = configured_token()
        if (
            not expected
            or not path.startswith(PROTECTED_PREFIXES)
            or scope.get("method") == "OPTIONS"
        ):
            return await self.app(scope, receive, send)

        headers = {k.decode().lower(): v.decode() for k, v in scope["headers"]}
        provided = headers.get("x-odysseus-token")
        authorization = headers.get("authorization", "")
        if not provided and authorization.lower().startswith("bearer "):
            provided = authorization[7:].strip()

        if token_matches(provided, expected):
            return await self.app(scope, receive, send)

        body = json.dumps({"detail": "Authentication required."}).encode()
        await send({
            "type": "http.response.start",
            "status": 401,
            "headers": [
                (b"content-type", b"application/json"),
                (b"content-length", str(len(body)).encode()),
                (b"www-authenticate", b"Bearer"),
            ],
        })
        await send({"type": "http.response.body", "body": body})
