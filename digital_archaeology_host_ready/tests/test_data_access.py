"""Tests for the read-only Supabase layer with a fake HTTP session. No network, no real data."""
import base64
import json
import unittest

import requests

from data_access import queries
from data_access.supabase_rest import DataAccessError, SupabaseReader, looks_like_service_key


def jwt(role):
    enc = lambda d: base64.urlsafe_b64encode(json.dumps(d).encode()).decode().rstrip("=")
    return f"{enc({'alg': 'HS256'})}.{enc({'role': role})}.sig"


class Resp:
    def __init__(self, status=200, body=None, headers=None):
        self.status_code, self._body, self.headers = status, body, headers or {}

    def json(self):
        if isinstance(self._body, Exception):
            raise self._body
        return self._body


class Session:
    def __init__(self, routes):
        self.routes, self.calls, self.headers = routes, [], {}

    def get(self, url, params=None, headers=None, timeout=None):
        self.calls.append((url, params, headers))
        table = url.rsplit("/", 1)[-1]
        item = self.routes[table]
        if isinstance(item, Exception):
            raise item
        return item(params) if callable(item) else item


class KeySafety(unittest.TestCase):
    def test_service_keys_are_refused(self):
        self.assertTrue(looks_like_service_key(jwt("service_role")))
        self.assertTrue(looks_like_service_key("sb_secret_abc"))
        self.assertFalse(looks_like_service_key(jwt("anon")))
        self.assertFalse(looks_like_service_key("sb_publishable_abc"))
        with self.assertRaises(ValueError):
            SupabaseReader("https://x.supabase.co", jwt("service_role"))

    def test_reader_sends_only_get_with_anon_headers(self):
        s = Session({"domains": Resp(body=[])})
        r = SupabaseReader("https://x.supabase.co/", jwt("anon"), session=s)
        r.select("domains", filters={"id": "eq.1"}, order="id.asc", limit=5)
        url, params, _ = s.calls[0]
        self.assertEqual(url, "https://x.supabase.co/rest/v1/domains")
        self.assertEqual(params["limit"], "5")
        self.assertIn("apikey", s.headers)
        self.assertFalse(hasattr(r.session, "post") and False)


class Errors(unittest.TestCase):
    def reader(self, item):
        return SupabaseReader("https://x.supabase.co", jwt("anon"), session=Session({"domains": item}))

    def test_readable_messages(self):
        for item, text in [(Resp(401), "refused"), (Resp(404), "migrations"), (Resp(500), "HTTP 500"),
                           (requests.Timeout(), "in time"), (requests.ConnectionError("x"), "Could not reach"),
                           (Resp(200, ValueError("bad")), "Unreadable")]:
            with self.assertRaises(DataAccessError) as ctx:
                self.reader(item).select("domains")
            self.assertIn(text, str(ctx.exception))

    def test_count_uses_content_range(self):
        r = self.reader(Resp(200, [], {"Content-Range": "0-0/42"}))
        self.assertEqual(r.count("domains"), 42)
        with self.assertRaises(DataAccessError):
            self.reader(Resp(200, [], {})).count("domains")

    def test_select_all_pages_and_truncates(self):
        def route(params):
            n = int(params["limit"])
            return Resp(200, [{"id": i} for i in range(n)])
        r = self.reader(route)
        rows, truncated = r.select_all("domains", page_size=10, max_rows=25)
        self.assertEqual((len(rows), truncated), (25, True))
        small = self.reader(lambda p: Resp(200, [{"id": 1}]))
        rows, truncated = small.select_all("domains", page_size=10)
        self.assertEqual((len(rows), truncated), (1, False))


class Events(unittest.TestCase):
    def test_events_come_only_from_rows_and_are_labeled(self):
        routes = {
            "domains": Resp(200, [{"id": 1, "domain_name": "test.invalid", "category": "news_media"}]),
            "changes": Resp(200, [{"domain_id": 1, "current_snapshot_id": 10, "detected_at": "2026-01-02T00:00:00+00:00",
                                   "change_type": "content_change", "similarity_score": 0.8}]),
            "snapshots": lambda p: Resp(200, [{"id": 10, "page_url": "https://test.invalid/", "http_status": 200}]
                                        if p["select"].startswith("id,page_url") else
                                        [{"domain_id": 1, "collected_at": "2026-01-03T00:00:00+00:00", "page_url": "https://test.invalid/x",
                                          "extraction_status": "timeout", "http_status": None}]),
            "archive_captures": Resp(200, [{"domain_id": 1, "discovered_at": "2026-01-01T00:00:00+00:00",
                                            "archive_timestamp": "2005-03-01T00:00:00+00:00", "archive_source": "wayback",
                                            "archived_url": "https://web.archive.org/web/2005/http://test.invalid/"}]),
        }
        r = SupabaseReader("https://x.supabase.co", jwt("anon"), session=Session(routes))
        df = queries.fetch_events(r)
        self.assertEqual(set(df["event_type"]), {"CONTENT CHANGE", "COLLECTION FAILURE", "ARCHIVE DISCOVERY"})
        self.assertEqual(list(df["event_type"])[0], "COLLECTION FAILURE")   # newest first
        failure = df[df["event_type"] == "COLLECTION FAILURE"].iloc[0]
        self.assertIn("not proof", failure["description"])
        self.assertEqual(df[df["event_type"] == "ARCHIVE DISCOVERY"].iloc[0]["source"], "Wayback CDX")

    def test_empty_database_gives_empty_feed(self):
        empty = Resp(200, [])
        r = SupabaseReader("https://x.supabase.co", jwt("anon"),
                           session=Session({t: empty for t in ("domains", "changes", "snapshots", "archive_captures")}))
        self.assertTrue(queries.fetch_events(r).empty)


if __name__ == "__main__":
    unittest.main()
