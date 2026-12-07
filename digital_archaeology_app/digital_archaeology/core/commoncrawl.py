"""Small, respectful client for the Common Crawl URL index.

The index returns metadata and WARC locations; it is a periodic crawl, not a live
availability check. This client deliberately does not download WARC payloads.
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass
from datetime import datetime, timezone

import requests

INDEX_LIST_URL = "https://index.commoncrawl.org/collinfo.json"
INDEX_ROOT = "https://index.commoncrawl.org"


class CommonCrawlError(RuntimeError):
    """The Common Crawl index could not be queried or returned invalid data."""


@dataclass(frozen=True)
class CrawlCapture:
    original_url: str
    timestamp: str
    mime_type: str | None
    http_status: int | None
    digest: str | None
    length: int | None
    filename: str | None
    offset: int | None
    collection: str

    @property
    def captured_at(self) -> datetime:
        return datetime.strptime(self.timestamp, "%Y%m%d%H%M%S").replace(tzinfo=timezone.utc)

    @property
    def year(self) -> int:
        return int(self.timestamp[:4])


class CommonCrawlClient:
    def __init__(self, session: requests.Session | None = None, user_agent: str = "DigitalArchaeologyMN/0.1",
                 timeout: float = 60.0, min_interval: float = 1.0):
        self.session = session or requests.Session()
        self.session.headers.update({"User-Agent": user_agent})
        self.timeout = timeout
        self.min_interval = min_interval
        self._last_request: float | None = None

    def _wait_turn(self) -> None:
        now = time.monotonic()
        if self._last_request is not None:
            delay = self.min_interval - (now - self._last_request)
            if delay > 0:
                time.sleep(delay)
        self._last_request = time.monotonic()

    def collections(self) -> list[dict]:
        try:
            self._wait_turn()
            response = self.session.get(INDEX_LIST_URL, timeout=self.timeout)
            response.raise_for_status()
            rows = response.json()
        except (requests.RequestException, ValueError) as error:
            raise CommonCrawlError(f"Could not load the Common Crawl collection list: {error}") from error
        if not isinstance(rows, list):
            raise CommonCrawlError("Common Crawl returned an unexpected collection list.")
        return rows

    def query(self, domain: str, collection_id: str, *, limit: int = 5000,
              mime_type: str | None = "text/html") -> list[CrawlCapture]:
        if not domain or "/" in domain or "://" in domain:
            raise ValueError("Enter a domain name without a URL scheme or path.")
        if not collection_id.startswith("CC-MAIN-") or not collection_id[8:].replace("-", "").isalnum():
            raise ValueError("Choose a collection from the Common Crawl collection list.")
        params = {"url": f"{domain}/*", "output": "json", "matchType": "domain",
                  "fl": "url,timestamp,mime,status,digest,length,filename,offset", "limit": str(limit)}
        if mime_type:
            params["filter"] = f"mime:{mime_type}"
        try:
            self._wait_turn()
            response = self.session.get(f"{INDEX_ROOT}/{collection_id}-index", params=params,
                                        timeout=self.timeout)
            response.raise_for_status()
        except requests.RequestException as error:
            raise CommonCrawlError(f"Common Crawl query failed: {error}") from error

        records = []
        for line in response.text.splitlines():
            try:
                item = json.loads(line)
                records.append(CrawlCapture(
                    original_url=str(item["url"]), timestamp=str(item["timestamp"]),
                    mime_type=item.get("mime"),
                    http_status=int(item["status"]) if str(item.get("status", "")).isdigit() else None,
                    digest=item.get("digest"), length=int(item["length"]) if str(item.get("length", "")).isdigit() else None,
                    filename=item.get("filename"), offset=int(item["offset"]) if str(item.get("offset", "")).isdigit() else None,
                    collection=collection_id,
                ))
            except (ValueError, KeyError, TypeError):
                # The API can include an error object as NDJSON; preserve the distinction
                # between a failed query and an empty, valid result.
                try:
                    error_item = json.loads(line)
                except ValueError:
                    raise CommonCrawlError("Common Crawl returned an unreadable index record.")
                if isinstance(error_item, dict) and error_item.get("error"):
                    raise CommonCrawlError(str(error_item["error"]))
                raise CommonCrawlError("Common Crawl returned an index record with missing fields.")
        return records
