"""Device identity: ars_did cookie with an X-ARS-Device header fallback (design-plan §7)."""

from __future__ import annotations

import re
import secrets

from fastapi import Request, Response

COOKIE = "ars_did"
HEADER = "X-ARS-Device"
MAX_AGE = 31536000
_ID_RE = re.compile(r"^[A-Za-z0-9_-]{16,64}$")


def new_device_id() -> str:
    return secrets.token_urlsafe(16)  # 128 bits


def _valid(value: str | None) -> str | None:
    return value if value and _ID_RE.match(value) else None


def read_device(request: Request) -> tuple[str | None, bool]:
    """Return (device_id, came_from_cookie). Order: cookie, then header."""
    cookie = _valid(request.cookies.get(COOKIE))
    if cookie:
        return cookie, True
    header = _valid(request.headers.get(HEADER))
    if header:
        return header, False
    return None, False


def is_https(request: Request) -> bool:
    proto = request.headers.get("x-forwarded-proto", "")
    return proto.split(",")[0].strip() == "https" or request.url.scheme == "https"


def set_device_cookie(request: Request, response: Response, device_id: str) -> None:
    response.set_cookie(
        COOKIE,
        device_id,
        max_age=MAX_AGE,
        path="/",
        httponly=True,
        samesite="lax",
        secure=is_https(request),
    )


def client_ip(request: Request) -> str | None:
    """For logging and the abuse cap only. Behind the tunnel every peer is 127.0.0.1."""
    ip = request.headers.get("cf-connecting-ip")
    if ip:
        return ip.strip()
    return request.client.host if request.client else None
