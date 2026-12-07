"""
Text handling for DIGITAL ARCHAEOLOGY: HTML -> clean text blocks -> fingerprint.

Used by the collection worker (live pages) and by the Comparison Lab (archived pages),
so both sides are processed identically and their texts can be compared fairly.

Standard library only.
"""
from __future__ import annotations

import hashlib
import re
import unicodedata
from dataclasses import dataclass, field
from html.parser import HTMLParser

# Tags whose content is never page text.
SKIP_TAGS = {"script", "style", "noscript", "template", "svg", "iframe"}
# Navigation and footers repeat on every page and change for reasons unrelated to content.
BOILERPLATE_TAGS = {"nav", "footer"}
# Tags that end a text block.
BLOCK_TAGS = {
    "p", "div", "section", "article", "main", "header", "li", "ul", "ol", "tr", "table", "br", "hr",
    "h1", "h2", "h3", "h4", "h5", "h6", "blockquote", "pre", "figcaption", "dt", "dd", "form", "aside",
}

_ZERO_WIDTH = dict.fromkeys(map(ord, "\u200b\u200c\u200d\u2060\ufeff"), None)


def normalize_text(text: str) -> str:
    """Unicode NFC, no zero-width characters, every run of whitespace becomes one space."""
    text = unicodedata.normalize("NFC", text).translate(_ZERO_WIDTH).replace("\u00a0", " ")
    return re.sub(r"\s+", " ", text).strip()


def content_fingerprint(text: str) -> str:
    """SHA-256 (hex) of the normalised text. The same text always gives the same fingerprint."""
    return hashlib.sha256(normalize_text(text).encode("utf-8")).hexdigest()


def decode_html(content: bytes, header_charset: str | None = None) -> str:
    """Decode bytes using the HTTP charset, then a <meta> charset, then UTF-8. Never raises."""
    candidates = []
    if header_charset:
        candidates.append(header_charset)
    meta = re.search(rb"<meta[^>]+charset=[\"']?\s*([A-Za-z0-9_\-]+)", content[:4096], re.I)
    if meta:
        candidates.append(meta.group(1).decode("ascii", "ignore"))
    candidates.append("utf-8")
    for charset in candidates:
        try:
            return content.decode(charset)
        except (LookupError, UnicodeDecodeError):
            continue
    return content.decode("utf-8", errors="replace")


@dataclass
class ExtractedPage:
    title: str = ""
    html_lang: str | None = None
    blocks: list[str] = field(default_factory=list)

    @property
    def text(self) -> str:
        return "\n".join(self.blocks)


class _Extractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.page = ExtractedPage()
        self._skip_depth = 0
        self._boilerplate_depth = 0
        self._in_title = False
        self._buffer: list[str] = []

    def _flush(self) -> None:
        block = normalize_text(" ".join(self._buffer))
        self._buffer = []
        if block:
            self.page.blocks.append(block)

    def handle_starttag(self, tag, attrs):
        if tag == "html" and not self.page.html_lang:
            self.page.html_lang = dict(attrs).get("lang")
        if tag == "title":
            self._in_title = True
        if tag in SKIP_TAGS:
            self._skip_depth += 1
        elif tag in BOILERPLATE_TAGS:
            self._flush()
            self._boilerplate_depth += 1
        elif tag in BLOCK_TAGS:
            self._flush()

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        if tag in SKIP_TAGS:
            self._skip_depth = max(0, self._skip_depth - 1)
        elif tag in BOILERPLATE_TAGS:
            self._flush()
            self._boilerplate_depth = max(0, self._boilerplate_depth - 1)
        elif tag in BLOCK_TAGS:
            self._flush()

    def handle_data(self, data):
        if self._in_title:
            self.page.title += data
            return
        if self._skip_depth or self._boilerplate_depth:
            return
        self._buffer.append(data)

    def close(self):
        super().close()
        self._flush()
        self.page.title = normalize_text(self.page.title)


def extract_text(html: str) -> ExtractedPage:
    """Return the page title, declared language and readable text blocks of an HTML document."""
    parser = _Extractor()
    parser.feed(html)
    parser.close()
    return parser.page


def detect_language(text: str, html_lang: str | None = None) -> str | None:
    """
    Best-effort language guess. Returns 'mn' (Mongolian Cyrillic), 'mn-Mong' (traditional
    Mongolian script), 'en', or None when unsure. A heuristic, not a trained model:
      * Mongolian Cyrillic is recognised by the letters Ү/ү and Ө/ө, which Russian lacks.
      * Cyrillic text without them stays undetermined (could be Russian, or a short Mongolian text).
    If the text is inconclusive, the page's own <html lang> is used.
    """
    sample = normalize_text(text)[:20000]
    letters = [c for c in sample if c.isalpha()]
    if letters:
        cyrillic = sum("\u0400" <= c <= "\u04ff" for c in letters)
        traditional = sum("\u1800" <= c <= "\u18af" for c in letters)
        latin = sum(("a" <= c.lower() <= "z") for c in letters)
        total = len(letters)
        if traditional / total >= 0.3:
            return "mn-Mong"
        if cyrillic / total >= 0.5:
            special = sum(c in "ҮүӨө" for c in letters)
            if special / max(cyrillic, 1) >= 0.005:
                return "mn"
        elif latin / total >= 0.8:
            words = re.findall(r"[a-z]+", sample.lower())
            hits = sum(w in {"the", "and", "of", "to", "in", "is", "for", "with", "on"} for w in words)
            if hits >= 3:
                return "en"
    if html_lang:
        return html_lang.split("-")[0].lower() or None
    return None
