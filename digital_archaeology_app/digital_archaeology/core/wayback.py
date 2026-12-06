"""
Internet Archive (Wayback Machine) client for DIGITAL ARCHAEOLOGY.

  * query()          - list captures of a domain from the CDX index
  * fetch_snapshot() - download one archived page (raw, without the Wayback toolbar)

Politeness and reliability:
  * an identifying User-Agent (set it to something with a contact address)
  * a minimum interval between requests (rate limit)
  * request timeouts, and retries with backoff on 429 / 5xx
  * an on-disk cache so repeated queries do not hit the Internet Archive again

An empty result means the index returned no captures. It is returned as an empty list,
never filled in or estimated.

NOT YET TESTED against the live service (the build sandbox has no internet access);
the parsing and retry logic is covered by unit tests with a fake HTTP session.
"""
from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import requests

CDX_URL = "https://web.archive.org/cdx/search/cdx"
REPLAY_URL = "https://web.archive.org/web/{timestamp}{flag}/{original}"
FIELDS = "timestamp,original,mimetype,statuscode,digest,length"
DEFAULT_USER_AGENT = "DigitalArchaeologyMN/0.1 (research project; set a contact address here)"


class WaybackError(RuntimeError):
    """The Internet Archive could not be reached or returned an unusable answer."""


@dataclass(frozen=True)
class Capture:
    original_url: str
    archive_timestamp: str          # 14 digits, YYYYMMDDhhmmss, as the archive records it
    mime_type: str | None
    http_status: int | None         # None when the archive stores no status (e.g. revisit records)
    digest: str | None

    @property
    def captured_at(self) -> datetime:
        return datetime.strptime(self.archive_timestamp.ljust(14, "0")[:14], "%Y%m%d%H%M%S").replace(
            tzinfo=timezone.utc)

    @property
    def year(self) -> int:
        return int(self.archive_timestamp[:4])

    @property
    def archived_url(self) -> str:
        """Link to view the capture in the Wayback Machine (with its toolbar)."""
        return snapshot_url(self.archive_timestamp, self.original_url)

    def to_record(self, domain_id: int) -> dict:
        """Row for the archive_captures table."""
        return {
            "domain_id": domain_id, "original_url": self.original_url,
            "archive_timestamp": self.captured_at.isoformat(), "archive_source": "wayback",
            "mime_type": self.mime_type, "http_status": self.http_status,
            "archived_url": self.archived_url, "digest": self.digest,
        }


def snapshot_url(timestamp: str, original: str, raw: bool = False) -> str:
    """Wayback URL for a capture. raw=True returns the original bytes without the toolbar."""
    return REPLAY_URL.format(timestamp=timestamp, flag="id_" if raw else "", original=original)


def parse_cdx_json(rows: list) -> list[Capture]:
    """
    Parse CDX output=json: a list of rows whose first row is the header.
    An empty list means no captures.
    """
    if not rows or len(rows) < 2:
        return []
    header = rows[0]
    index = {name: i for i, name in enumerate(header)}
    captures = []
    for row in rows[1:]:
        try:
            status = row[index["statuscode"]]
            captures.append(Capture(
                original_url=row[index["original"]],
                archive_timestamp=row[index["timestamp"]],
                mime_type=row[index["mimetype"]] if row[index["mimetype"]] not in ("", "-") else None,
                http_status=int(status) if str(status).isdigit() else None,
                digest=row[index["digest"]] if "digest" in index else None,
            ))
        except (KeyError, IndexError, ValueError):
            continue  # skip a malformed row rather than guessing its values
    return captures


class WaybackClient:
    def __init__(self, session: requests.Session | None = None, user_agent: str = DEFAULT_USER_AGENT,
                 min_interval: float = 1.0, timeout: float = 30.0, max_retries: int = 3,
                 cache_dir: str | Path | None = None, cache_ttl_hours: float = 24.0,
                 sleep=time.sleep, clock=time.monotonic):
        self.session = session or requests.Session()
        self.session.headers.update({"User-Agent": user_agent})
        self.min_interval = min_interval
        self.timeout = timeout
        self.max_retries = max_retries
        self.cache_dir = Path(cache_dir) if cache_dir else None
        self.cache_ttl = cache_ttl_hours * 3600
        self._sleep, self._clock = sleep, clock
        self._last_request: float | None = None
        if self.cache_dir:
            self.cache_dir.mkdir(parents=True, exist_ok=True)

    # -- HTTP with rate limit and retries ----------------------------------
    def _wait_turn(self) -> None:
        if self._last_request is not None:
            wait = self.min_interval - (self._clock() - self._last_request)
            if wait > 0:
                self._sleep(wait)
        self._last_request = self._clock()

    def _get(self, url: str, params: dict | None = None) -> requests.Response:
        last_error: Exception | None = None
        for attempt in range(self.max_retries):
            self._wait_turn()
            try:
                response = self.session.get(url, params=params, timeout=self.timeout)
            except (requests.Timeout, requests.ConnectionError) as error:
                last_error = error
            else:
                if response.status_code == 429 or response.status_code >= 500:
                    last_error = WaybackError(f"HTTP {response.status_code} from the Internet Archive")
                else:
                    return response
            self._sleep(2 ** attempt)  # back off: 1 s, 2 s, 4 s
        raise WaybackError(f"Request failed after {self.max_retries} attempts: {last_error}")

    # -- cache ---------------------------------------------------------------
    def _cache_path(self, params: dict) -> Path | None:
        if not self.cache_dir:
            return None
        key = hashlib.sha256(json.dumps(params, sort_keys=True).encode()).hexdigest()
        return self.cache_dir / f"cdx_{key}.json"

    def _cache_read(self, path: Path | None):
        if path and path.exists() and time.time() - path.stat().st_mtime < self.cache_ttl:
            return json.loads(path.read_text(encoding="utf-8"))
        return None

    # -- public API -----------------------------------------------------------
    def query(self, domain: str, *, match_type: str = "domain", year_from: int | None = None,
              year_to: int | None = None, statuses: list[int] | None = None,
              mime_type: str | None = None, collapse: str | None = None,
              limit: int | None = None, use_cache: bool = True) -> list[Capture]:
        """
        Captures of a domain from the CDX index.

        match_type: 'exact' (one URL), 'prefix', 'host' or 'domain' (the domain and its subdomains).
        collapse:   e.g. 'timestamp:6' keeps one capture per month, 'timestamp:8' one per day.
        statuses:   keep only these HTTP status codes (the Internet Archive filters by regex).
        """
        params: dict = {"url": domain, "matchType": match_type, "output": "json", "fl": FIELDS}
        if year_from:
            params["from"] = str(year_from)
        if year_to:
            params["to"] = str(year_to)
        filters = []
        if statuses:
            filters.append("statuscode:(" + "|".join(str(s) for s in statuses) + ")")
        if mime_type:
            filters.append(f"mimetype:{mime_type}")
        if filters:
            params["filter"] = filters
        if collapse:
            params["collapse"] = collapse
        if limit:
            params["limit"] = str(limit)

        path = self._cache_path(params) if use_cache else None
        rows = self._cache_read(path)
        if rows is None:
            response = self._get(CDX_URL, params)
            if response.status_code != 200:
                raise WaybackError(f"CDX query returned HTTP {response.status_code}")
            text = response.text.strip()
            try:
                rows = json.loads(text) if text else []
            except ValueError as error:
                raise WaybackError(f"CDX query returned unreadable data: {error}") from error
            if path:
                path.write_text(json.dumps(rows), encoding="utf-8")
        return parse_cdx_json(rows)

    def fetch_snapshot(self, timestamp: str, original: str) -> tuple[int, bytes, str | None]:
        """
        Download one archived page as the original bytes (no toolbar).
        Returns (HTTP status, content, charset from the response headers).
        """
        response = self._get(snapshot_url(timestamp, original, raw=True))
        content_type = response.headers.get("Content-Type", "")
        charset = response.encoding if "charset=" in content_type.lower() else None
        return response.status_code, response.content, charset
