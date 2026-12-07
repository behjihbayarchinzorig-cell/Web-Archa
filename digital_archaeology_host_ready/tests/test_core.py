"""
Unit tests for core logic. Run from the project folder:
    python -m unittest discover -s tests -v

HTML, text and CDX rows below are synthetic test fixtures that only exercise the code.
They are never stored in the database or shown in the app. Nothing here touches the network.
"""
import json
import tempfile
import unittest

from core import archive_stats, change_detection as cd, text_utils as tu, wayback as wb


class TextExtraction(unittest.TestCase):
    HTML = """<html lang="mn"><head><title> Тест  хуудас </title><script>var x = 1;</script></head>
    <body><nav>Menu Home About</nav><h1>Монгол   сайт</h1><p>Эхний   догол мөр.</p>
    <style>p{color:red}</style><div>Хоёр<br>дахь</div><footer>Footer text</footer></body></html>"""

    def test_blocks_title_and_boilerplate(self):
        page = tu.extract_text(self.HTML)
        self.assertEqual(page.title, "Тест хуудас")
        self.assertEqual(page.html_lang, "mn")
        self.assertEqual(page.blocks, ["Монгол сайт", "Эхний догол мөр.", "Хоёр", "дахь"])
        self.assertNotIn("Menu", page.text)
        self.assertNotIn("Footer", page.text)
        self.assertNotIn("var x", page.text)

    def test_normalize_and_fingerprint_ignore_whitespace_only_differences(self):
        a, b = "Сайн   байна уу\n\n", "Сайн байна\u00a0уу"
        self.assertEqual(tu.normalize_text(a), "Сайн байна уу")
        self.assertEqual(tu.content_fingerprint(a), tu.content_fingerprint(b))
        self.assertNotEqual(tu.content_fingerprint(a), tu.content_fingerprint("Сайн байна уу!"))
        self.assertEqual(len(tu.content_fingerprint(a)), 64)

    def test_decode_never_raises(self):
        self.assertEqual(tu.decode_html("Өнөөдөр".encode("utf-8")), "Өнөөдөр")
        self.assertEqual(tu.decode_html("Өнөөдөр".encode("utf-8"), "no-such-charset"), "Өнөөдөр")
        self.assertIsInstance(tu.decode_html(b"\xff\xfe\x00bad"), str)


class Language(unittest.TestCase):
    def test_mongolian_cyrillic(self):
        self.assertEqual(tu.detect_language("Монгол улсын төрийн мэдээлэл, үйлчилгээ"), "mn")

    def test_cyrillic_without_mongolian_letters_is_undetermined(self):
        self.assertIsNone(tu.detect_language("Привет, как дела, это обычный русский текст"))

    def test_english_and_fallback_to_html_lang(self):
        self.assertEqual(tu.detect_language("This is the news of the day and the weather in the city"), "en")
        self.assertEqual(tu.detect_language("12345 !!!", html_lang="mn-MN"), "mn")
        self.assertIsNone(tu.detect_language("12345 !!!"))


class Diff(unittest.TestCase):
    def test_identical_and_empty(self):
        self.assertEqual(cd.diff_texts("a b\nc d", "a b\nc d").similarity, 1.0)
        self.assertEqual(cd.diff_texts("", "").similarity, 1.0)
        self.assertEqual(cd.diff_texts("", "something").similarity, 0.0)

    def test_added_removed_modified(self):
        old = "Header line here\nThe committee meets on Monday at ten\nOld notice to be removed"
        new = "Header line here\nThe committee meets on Tuesday at ten\nA brand new paragraph appears"
        d = cd.diff_texts(old, new)
        self.assertEqual(d.unchanged_blocks, 1)
        self.assertEqual(len(d.modified), 1)
        self.assertIn("Monday", d.modified[0][0])
        self.assertEqual(d.removed, ["Old notice to be removed"])
        self.assertEqual(d.added, ["A brand new paragraph appears"])
        self.assertTrue(0.0 < d.similarity < 1.0)

    def test_excerpt_respects_database_limit(self):
        self.assertIsNone(cd.excerpt([]))
        self.assertLessEqual(len(cd.excerpt(["x" * 50000])), cd.EXCERPT_LIMIT)


def obs(text="Page body text that is long enough to matter", status="ok"):
    return cd.Observation(status, 200 if status == "ok" else None,
                          tu.content_fingerprint(text) if status == "ok" else None, text)


def prev(text="Page body text that is long enough to matter", **kw):
    base = dict(last_ok_hash=tu.content_fingerprint(text), last_ok_text=text, last_attempt_ok=True,
                has_any_snapshot=True, domain_has_other_snapshots=True)
    base.update(kw)
    return cd.PreviousState(**base)


class Classification(unittest.TestCase):
    def test_failed_request_is_an_observation_not_a_change(self):
        for status in ("failed", "timeout", "blocked_by_robots", "non_text", "empty"):
            d = cd.classify_change(prev(), obs(status=status))
            self.assertTrue(d.record_snapshot)
            self.assertIsNone(d.change_type)

    def test_first_ever_visit_is_baseline_not_new_page(self):
        d = cd.classify_change(cd.PreviousState(), obs())
        self.assertTrue(d.record_snapshot)
        self.assertIsNone(d.change_type)

    def test_first_visit_of_new_page_on_known_domain(self):
        d = cd.classify_change(cd.PreviousState(domain_has_other_snapshots=True), obs())
        self.assertEqual(d.change_type, "new_page")

    def test_identical_content_creates_nothing(self):
        d = cd.classify_change(prev(), obs())
        self.assertFalse(d.record_snapshot)
        self.assertIsNone(d.change_type)

    def test_meaningful_change(self):
        old = "Announcement one is here for everyone.\nSecond paragraph stays unchanged for readers."
        new = old + "\nA completely new announcement was published today about the budget."
        d = cd.classify_change(prev(old), obs(new))
        self.assertEqual(d.change_type, "content_change")
        self.assertEqual(len(d.diff.added), 1)

    def test_number_only_change_is_not_meaningful(self):
        d = cd.classify_change(prev("Visitors today: 1234 people have viewed this page"),
                               obs("Visitors today: 9876 people have viewed this page"))
        self.assertTrue(d.record_snapshot)
        self.assertIsNone(d.change_type)

    def test_tiny_change_is_not_meaningful(self):
        base = "A long stable paragraph of text that is repeated on this page for readers. " * 3
        d = cd.classify_change(prev(base), obs(base + " ok"))
        self.assertIsNone(d.change_type)

    def test_restored_access(self):
        d = cd.classify_change(prev(last_attempt_ok=False), obs())
        self.assertEqual(d.change_type, "restored_access")

    def test_same_observation_twice_gives_one_event(self):
        text = "Announcement one is here for everyone.\nA completely new announcement was published today."
        first = cd.classify_change(prev("Old unrelated page content that was here before this edit"), obs(text))
        self.assertEqual(first.change_type, "content_change")
        second = cd.classify_change(prev(text), obs(text))   # next visit: state now holds the new text
        self.assertFalse(second.record_snapshot)
        self.assertIsNone(second.change_type)


class FakeResponse:
    def __init__(self, status=200, text="", content=b"", headers=None):
        self.status_code, self.text, self.content = status, text, content
        self.headers, self.encoding = headers or {}, None


class FakeSession:
    def __init__(self, responses):
        self.responses, self.calls, self.headers = list(responses), [], {}

    def get(self, url, params=None, timeout=None):
        self.calls.append((url, params, timeout))
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


CDX_ROWS = [["timestamp", "original", "mimetype", "statuscode", "digest", "length"],
            ["20010305123000", "http://example.mn/", "text/html", "200", "AAA", "1000"],
            ["20050101000000", "http://example.mn/about", "text/html", "-", "BBB", "2000"],
            ["20050607000000", "http://example.mn/", "warc/revisit", "301", "CCC", "300"]]


class WaybackParsing(unittest.TestCase):
    def test_parse_rows(self):
        caps = wb.parse_cdx_json(CDX_ROWS)
        self.assertEqual(len(caps), 3)
        self.assertEqual(caps[0].year, 2001)
        self.assertEqual(caps[0].http_status, 200)
        self.assertIsNone(caps[1].http_status)
        self.assertEqual(caps[0].archived_url, "https://web.archive.org/web/20010305123000/http://example.mn/")
        self.assertEqual(wb.snapshot_url("2001", "http://x.mn/", raw=True), "https://web.archive.org/web/2001id_/http://x.mn/")
        self.assertEqual(caps[0].to_record(7)["archive_source"], "wayback")

    def test_empty_and_header_only_mean_no_captures(self):
        self.assertEqual(wb.parse_cdx_json([]), [])
        self.assertEqual(wb.parse_cdx_json([CDX_ROWS[0]]), [])

    def test_malformed_row_is_skipped_not_invented(self):
        self.assertEqual(len(wb.parse_cdx_json([CDX_ROWS[0], ["20010101000000"], CDX_ROWS[1]])), 1)


class WaybackClient(unittest.TestCase):
    def client(self, responses, **kw):
        sleeps = []
        c = wb.WaybackClient(session=FakeSession(responses), sleep=sleeps.append, **kw)
        return c, sleeps

    def test_query_builds_parameters(self):
        c, _ = self.client([FakeResponse(text=json.dumps(CDX_ROWS))])
        caps = c.query("example.mn", year_from=2000, year_to=2010, statuses=[200], collapse="timestamp:6", limit=50)
        self.assertEqual(len(caps), 3)
        url, params, timeout = c.session.calls[0]
        self.assertEqual(params["url"], "example.mn")
        self.assertEqual(params["from"], "2000")
        self.assertEqual(params["filter"], ["statuscode:(200)"])
        self.assertEqual(params["collapse"], "timestamp:6")
        self.assertEqual(timeout, c.timeout)

    def test_empty_body_means_no_captures(self):
        c, _ = self.client([FakeResponse(text="")])
        self.assertEqual(c.query("nothing.mn"), [])

    def test_retries_then_succeeds(self):
        c, sleeps = self.client([FakeResponse(503), FakeResponse(429), FakeResponse(text=json.dumps(CDX_ROWS))])
        self.assertEqual(len(c.query("example.mn")), 3)
        self.assertEqual(len(c.session.calls), 3)
        self.assertIn(1, sleeps)

    def test_gives_up_with_clear_error(self):
        import requests
        c, _ = self.client([requests.Timeout("slow")] * 3)
        with self.assertRaises(wb.WaybackError):
            c.query("example.mn")

    def test_rate_limit_waits_between_requests(self):
        ticks = iter([0.0, 0.2, 0.2])  # 1st call sets the start, 2nd measures elapsed time, 3rd restarts it
        sleeps = []
        c = wb.WaybackClient(session=FakeSession([FakeResponse(text="[]"), FakeResponse(text="[]")]),
                             min_interval=1.0, sleep=sleeps.append, clock=lambda: next(ticks))
        c.query("a.mn"); c.query("b.mn")
        self.assertEqual(len(sleeps), 1)
        self.assertAlmostEqual(sleeps[0], 0.8)

    def test_cache_prevents_second_request(self):
        with tempfile.TemporaryDirectory() as tmp:
            c, _ = self.client([FakeResponse(text=json.dumps(CDX_ROWS))], cache_dir=tmp)
            c.query("example.mn"); c.query("example.mn")
            self.assertEqual(len(c.session.calls), 1)

    def test_use_cache_false_always_asks_the_archive(self):
        with tempfile.TemporaryDirectory() as tmp:
            c, _ = self.client([FakeResponse(text="[]"), FakeResponse(text="[]")], cache_dir=tmp)
            c.query("example.mn", use_cache=False); c.query("example.mn", use_cache=False)
            self.assertEqual(len(c.session.calls), 2)

    def test_fetch_snapshot_uses_raw_url(self):
        c, _ = self.client([FakeResponse(content=b"<html></html>", headers={"Content-Type": "text/html"})])
        status, content, charset = c.fetch_snapshot("20010305123000", "http://example.mn/")
        self.assertEqual((status, content, charset), (200, b"<html></html>", None))
        self.assertIn("20010305123000id_/", c.session.calls[0][0])


class ArchiveStats(unittest.TestCase):
    def caps(self, years):
        return [wb.Capture("http://x.mn/", f"{y}0101000000", "text/html", 200, None) for y in years]

    def test_years_gaps_and_summary(self):
        caps = self.caps([2001, 2001, 2002, 2006])
        per_year = archive_stats.captures_per_year(caps)
        self.assertEqual(per_year, {2001: 2, 2002: 1, 2003: 0, 2004: 0, 2005: 0, 2006: 1})
        gaps = archive_stats.find_gaps(per_year)
        self.assertEqual([(g.start_year, g.end_year, g.length) for g in gaps], [(2003, 2005, 3)])
        self.assertEqual(archive_stats.busiest_years(per_year, 1), [(2001, 2)])
        s = archive_stats.summarize(caps)
        self.assertEqual((s["total"], s["years_with_captures"]), (4, 3))

    def test_no_captures(self):
        self.assertEqual(archive_stats.captures_per_year([]), {})
        self.assertEqual(archive_stats.summarize([])["total"], 0)


if __name__ == "__main__":
    unittest.main()
