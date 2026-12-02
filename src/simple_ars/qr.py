"""QR codes as SVG strings, made on the server with segno."""

from __future__ import annotations

import io
from functools import lru_cache

import segno


@lru_cache(maxsize=512)
def qr_svg(url: str) -> str:
    buf = io.BytesIO()
    segno.make(url, error="m").save(
        buf, kind="svg", scale=1, border=0, dark="#000000", light="#ffffff", xmldecl=False, omitsize=True
    )
    return buf.getvalue().decode()
