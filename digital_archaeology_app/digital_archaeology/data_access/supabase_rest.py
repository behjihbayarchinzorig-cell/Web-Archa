"""
Read-only Supabase access for the Streamlit app, over Supabase's REST API (PostgREST).

Safety:
  * Only GET requests are ever sent, so this class cannot write.
  * It refuses a service role key. The app must only ever hold the public (anon) key,
    and Row Level Security (supabase/migrations/0002_rls.sql) allows that key to read only.

NOT YET TESTED against a live Supabase project; the request building, error handling and
key check are covered by unit tests with a fake HTTP session.
"""
from __future__ import annotations

import base64
import json

import requests


class DataAccessError(RuntimeError):
    """A readable message about why data could not be loaded."""


def looks_like_service_key(key: str) -> bool:
    """True for new-style secret keys and for JWT keys whose role is service_role."""
    if key.startswith("sb_secret_"):
        return True
    parts = key.split(".")
    if len(parts) == 3:
        try:
            payload = parts[1] + "=" * (-len(parts[1]) % 4)
            return json.loads(base64.urlsafe_b64decode(payload)).get("role") == "service_role"
        except (ValueError, json.JSONDecodeError):
            return False
    return False


class SupabaseReader:
    def __init__(self, url: str, anon_key: str, session: requests.Session | None = None, timeout: float = 15.0):
        if looks_like_service_key(anon_key):
            raise ValueError("A service role / secret key was supplied to the frontend. "
                             "Use the public anon key here and keep the service key in GitHub Actions only.")
        self.base = url.rstrip("/") + "/rest/v1"
        self.session = session or requests.Session()
        self.session.headers.update({"apikey": anon_key, "Authorization": f"Bearer {anon_key}"})
        self.timeout = timeout

    def _get(self, table: str, params: dict, extra_headers: dict | None = None) -> requests.Response:
        try:
            response = self.session.get(f"{self.base}/{table}", params=params, headers=extra_headers or {},
                                        timeout=self.timeout)
        except requests.Timeout as error:
            raise DataAccessError("The database did not answer in time.") from error
        except requests.RequestException as error:
            raise DataAccessError(f"Could not reach the database: {error}") from error
        if response.status_code in (401, 403):
            raise DataAccessError("The database refused access. Check the anon key and that "
                                  "0002_rls.sql was applied.")
        if response.status_code == 404:
            raise DataAccessError(f"Table '{table}' was not found. Run the SQL migrations first.")
        if response.status_code >= 400:
            raise DataAccessError(f"The database returned HTTP {response.status_code} for '{table}'.")
        return response

    def select(self, table: str, *, columns: str = "*", filters: dict | None = None,
               order: str | None = None, limit: int | None = None, offset: int | None = None) -> list[dict]:
        """filters use PostgREST syntax, e.g. {'monitoring_enabled': 'eq.true', 'id': 'in.(1,2)'}."""
        params: dict = {"select": columns, **(filters or {})}
        if order:
            params["order"] = order
        if limit is not None:
            params["limit"] = str(limit)
        if offset:
            params["offset"] = str(offset)
        try:
            return self._get(table, params).json()
        except ValueError as error:
            raise DataAccessError(f"Unreadable answer from '{table}'.") from error

    def count(self, table: str, filters: dict | None = None) -> int:
        response = self._get(table, {"select": "id", "limit": "1", **(filters or {})},
                             {"Prefer": "count=exact"})
        total = response.headers.get("Content-Range", "").split("/")[-1]
        if not total.isdigit():
            raise DataAccessError(f"The database did not report a row count for '{table}'.")
        return int(total)

    def select_all(self, table: str, *, columns: str = "*", filters: dict | None = None,
                   order: str | None = None, page_size: int = 1000, max_rows: int = 20000) -> tuple[list[dict], bool]:
        """Page through a table. Returns (rows, truncated) where truncated means max_rows was hit."""
        rows: list[dict] = []
        while len(rows) < max_rows:
            wanted = min(page_size, max_rows - len(rows))
            batch = self.select(table, columns=columns, filters=filters, order=order,
                                limit=wanted, offset=len(rows))
            rows.extend(batch)
            if len(batch) < wanted:      # the table ran out before the cap
                return rows, False
        return rows, True                # cap reached: there may be more rows we did not load
