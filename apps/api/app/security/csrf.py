"""CSRF token derivation and Origin checks for state-changing requests."""

import hashlib
import hmac
from urllib.parse import urlparse

from app.core.config import settings


def csrf_token_for(session_token: str) -> str:
    return hmac.new(
        settings.csrf_secret.encode("utf-8"),
        session_token.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def verify_csrf_token(session_token: str, provided: str | None) -> bool:
    if not provided:
        return False
    return hmac.compare_digest(csrf_token_for(session_token), provided)


def _origin(url: str) -> str | None:
    parsed = urlparse(url)
    if not parsed.scheme or not parsed.netloc:
        return None
    return f"{parsed.scheme}://{parsed.netloc}"


def allowed_origins() -> set[str]:
    origins: set[str] = set()
    for base in (settings.app_base_url, settings.api_base_url):
        origin = _origin(base)
        if origin is None:
            continue
        origins.add(origin)
        parsed = urlparse(base)
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        if parsed.hostname == "localhost":
            origins.add(f"{parsed.scheme}://127.0.0.1:{port}")
        elif parsed.hostname == "127.0.0.1":
            origins.add(f"{parsed.scheme}://localhost:{port}")
    return origins


def origin_allowed(origin: str | None, referer: str | None) -> bool:
    if origin:
        return origin in allowed_origins()
    if referer:
        referer_origin = _origin(referer)
        return referer_origin in allowed_origins() if referer_origin else False
    # Non-browser clients have no Origin; the CSRF token still protects them.
    return True
