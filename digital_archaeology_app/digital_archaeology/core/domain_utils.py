"""Clean user input into a domain name the CDX API and the database accept."""
from __future__ import annotations

import re
from urllib.parse import urlparse

_DOMAIN = re.compile(r"^(?=.{1,253}$)([a-z0-9\u0400-\u04ff]([a-z0-9\u0400-\u04ff-]{0,61}[a-z0-9\u0400-\u04ff])?\.)+[a-z0-9-]{2,63}$")


def normalize_domain(text: str) -> str | None:
    """
    'HTTPS://www.Example.mn/path?x=1' -> 'example.mn'.
    Returns None when the input is not a plausible domain name.
    """
    value = (text or "").strip().lower()
    if not value:
        return None
    if "://" not in value:
        value = "//" + value
    host = urlparse(value).hostname or ""
    host = host.removeprefix("www.").strip(".")
    return host if _DOMAIN.match(host) else None
