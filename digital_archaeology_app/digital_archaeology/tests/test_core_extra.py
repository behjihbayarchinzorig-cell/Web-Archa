"""Tests for diff rendering, domain cleanup, text analysis. Fixtures are synthetic."""
import unittest

from core import change_detection as cd, diff_render, domain_utils, text_analysis


class DiffOps(unittest.TestCase):
    def test_ops_follow_display_order(self):
        old = "Header stays\nMeeting on Monday at ten\nTo be removed entirely"
        new = "Header stays\nMeeting on Tuesday at ten\nBrand new line appears"
        d = cd.diff_texts(old, new)
        kinds = [k for k, _, _ in d.ops]
        self.assertEqual(kinds[0], "equal")
        self.assertIn("modified", kinds)
        self.assertEqual(len(d.ops), len(kinds))

    def test_render_escapes_html_and_marks_changes(self):
        d = cd.diff_texts("keep this\n<script>alert(1)</script> old", "keep this\nnew <b>bold</b> line here")
        left, right, truncated = diff_render.render_side_by_side(d)
        self.assertNotIn("<script>", left)
        self.assertNotIn("<b>", right)
        self.assertIn("&lt;script&gt;", left)
        self.assertFalse(truncated)

    def test_render_truncates(self):
        d = cd.diff_texts("\n".join(f"line {i} of the old page" for i in range(10)), "")
        _, _, truncated = diff_render.render_side_by_side(d, max_blocks=3)
        self.assertTrue(truncated)

    def test_inline_highlight(self):
        d = cd.diff_texts("The meeting is on Monday morning", "The meeting is on Tuesday morning")
        left, right, _ = diff_render.render_side_by_side(d)
        self.assertIn("<del>Monday</del>", left)
        self.assertIn("<ins>Tuesday</ins>", right)


class Domains(unittest.TestCase):
    def test_normalize(self):
        self.assertEqual(domain_utils.normalize_domain("HTTPS://www.Example.mn/a/b?x=1"), "example.mn")
        self.assertEqual(domain_utils.normalize_domain("news.example.mn"), "news.example.mn")
        self.assertEqual(domain_utils.normalize_domain("example.mn:8080"), "example.mn")

    def test_rejects_junk(self):
        for bad in ("", "   ", "not a domain", "localhost", "http://", "a..b", "-bad-.mn"):
            self.assertIsNone(domain_utils.normalize_domain(bad), bad)


class TextAnalysis(unittest.TestCase):
    def test_counts(self):
        r = text_analysis.analyze_text("Монгол улсын төрийн мэдээлэл. Монгол үндэстэн!")
        self.assertEqual(r["sentences"], 2)
        self.assertEqual(r["words"], 6)
        self.assertEqual(r["top_words"][0], ("монгол", 2))
        self.assertGreater(r["cyrillic_share"], 0.99)
        self.assertEqual(r["language_guess"], "mn")
        self.assertGreater(r["mongolian_letter_counts"]["ү"] + r["mongolian_letter_counts"]["ө"], 0)

    def test_empty_text(self):
        r = text_analysis.analyze_text("")
        self.assertEqual((r["words"], r["average_word_length"], r["cyrillic_share"]), (0, 0.0, 0.0))


if __name__ == "__main__":
    unittest.main()
