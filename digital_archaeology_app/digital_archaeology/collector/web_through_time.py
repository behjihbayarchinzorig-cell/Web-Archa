"""Reproducible Wayback collection for Web Through Time.

Input is an explicitly curated CSV (dataset_type, domain, website_name, country,
industry, description, source_url). Runs are resumable in SQLite and artifacts
are stored under data/web_through_time. No live site is used as historical data.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import logging
import re
import sqlite3
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlparse, urljoin

import requests

ROOT = Path(__file__).resolve().parents[1]
CDX_URL = "https://web.archive.org/cdx/search/cdx"
GLOBAL_PERIODS = ((1990, 1999, "G1"), (2000, 2009, "G2"),
                  (2010, 2015, "G3"), (2016, 2020, "G4"),
                  (2021, 2026, "G5"))
MONGOLIA_PERIODS = ((1996, 2000, "M1"), (2001, 2007, "M2"),
                    (2008, 2013, "M3"), (2014, 2019, "M4"),
                    (2020, 2026, "M5"))
FIELDS = "timestamp,original,mimetype,statuscode,digest,length"
LOG = logging.getLogger("web_through_time")


@dataclass
class Capture:
    timestamp: str
    original_url: str
    mime_type: str | None
    status_code: int | None
    digest: str | None
    content_length: int | None

    @property
    def archive_url(self):
        return f"https://web.archive.org/web/{self.timestamp}/{self.original_url}"

    @property
    def raw_url(self):
        return f"https://web.archive.org/web/{self.timestamp}id_/{self.original_url}"


class CDXCollector:
    def __init__(self, user_agent: str, delay: float = 1.5, timeout: float = 40,
                 retries: int = 4, session=None):
        self.session = session or requests.Session()
        self.session.headers.update({"User-Agent": user_agent})
        self.delay, self.timeout, self.retries = max(1.0, delay), timeout, retries
        self.last_request = 0.0

    def get(self, url, params=None):
        error = None
        for attempt in range(self.retries):
            pause = self.delay - (time.monotonic() - self.last_request)
            if pause > 0:
                time.sleep(pause)
            self.last_request = time.monotonic()
            try:
                response = self.session.get(url, params=params, timeout=self.timeout)
                if response.status_code == 429 or response.status_code >= 500:
                    error = RuntimeError(f"HTTP {response.status_code}")
                else:
                    response.raise_for_status()
                    return response
            except (requests.RequestException, RuntimeError) as exc:
                error = exc
            if attempt + 1 < self.retries:
                time.sleep(min(60, 2 ** attempt))
        raise RuntimeError(f"Request failed after {self.retries} attempts: {error}")

    def query(self, domain: str) -> list[Capture]:
        output, page = [], 0
        while True:
            params = {"url": domain, "matchType": "domain", "output": "json", "fl": FIELDS,
                      "filter": ["statuscode:200", "mimetype:text/html"],
                      # One representative capture per year keeps large domains such as
                      # microsoft.com queryable while preserving long-term coverage.
                      "collapse": "timestamp:4", "pageSize": "1000", "page": str(page)}
            rows = json.loads(self.get(CDX_URL, params).text or "[]")
            if not rows or len(rows) < 2:
                break
            header = rows[0]
            if page == 0 and "timestamp" not in header:
                raise RuntimeError(f"CDX returned an error row for {domain}: {rows[0]}")
            ix = {name: i for i, name in enumerate(header)}
            for row in rows[1:]:
                try:
                    val = lambda name: row[ix[name]] if name in ix else ""
                    ts, original = val("timestamp"), val("original")
                    if not re.fullmatch(r"\d{14}", ts):
                        continue
                    output.append(Capture(ts, original, val("mimetype") or None,
                        int(val("statuscode")) if val("statuscode").isdigit() else None,
                        val("digest") or None, int(val("length")) if val("length").isdigit() else None))
                except (IndexError, ValueError):
                    continue
            page += 1
        return sorted(output, key=lambda c: (c.timestamp, c.original_url))


def choose_representatives(captures: list[Capture], per_period: int = 4,
                           dataset_type: str = "global") -> tuple[list[Capture], dict]:
    """Select captures spaced through each period, suppressing within-period digest duplicates."""
    ordered = sorted(captures, key=lambda x: (x.timestamp, x.original_url))
    selected, periods = [], {}
    periods = MONGOLIA_PERIODS if dataset_type == "mongolia" else GLOBAL_PERIODS
    for start, end, name in periods:
        available = [c for c in ordered if start <= int(c.timestamp[:4]) <= end]
        in_period, seen = [], set()
        for c in available:
            if c.digest and c.digest in seen:
                continue
            if c.digest:
                seen.add(c.digest)
            in_period.append(c)
        if in_period:
            n = min(per_period, len(in_period))
            indices = sorted({round(i * (len(in_period) - 1) / max(1, n - 1)) for i in range(n)})
            selected.extend(in_period[i] for i in indices)
            periods[name] = {"available": True, "capture_count": len(available), "selected": len(indices)}
        else:
            periods[name] = {"available": False, "capture_count": 0, "selected": 0}
    # Preserve earliest/latest even if rounding did not pick them.
    if ordered:
        selected.extend((ordered[0], ordered[-1]))
    selected = list({(c.timestamp, c.original_url): c for c in selected}.values())
    return sorted(selected, key=lambda c: c.timestamp), periods


class FeatureParser(HTMLParser):
    SEMANTIC = {"article", "aside", "details", "figcaption", "figure", "footer", "header", "main", "mark", "nav", "section", "summary", "time"}
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.counts = {k: 0 for k in ("headings", "paragraphs", "links", "images", "scripts", "stylesheets", "forms", "tables", "iframes", "navigation", "semantic")}
        self.title = ""; self.meta = ""; self.title_on = False; self.text_parts = []; self.document_language = None
        self.link_urls = []; self.css_urls = []; self.js_urls = []; self.image_urls = []
        self.inline_css = 0; self.inline_js = 0; self.viewport = False; self.responsive = set()
        self.image_formats = set(); self.doctype = None; self.in_script = 0

    def handle_decl(self, decl): self.doctype = decl
    def handle_starttag(self, tag, attrs):
        a = dict(attrs); t = tag.lower()
        if t == "html": self.document_language = a.get("lang") or None
        if re.fullmatch(r"h[1-6]", t): self.counts["headings"] += 1
        for name, key in (("p", "paragraphs"), ("a", "links"), ("img", "images"), ("script", "scripts"), ("form", "forms"), ("table", "tables"), ("iframe", "iframes"), ("nav", "navigation")):
            if t == name: self.counts[key] += 1
        if t in self.SEMANTIC: self.counts["semantic"] += 1
        if t == "title": self.title_on = True
        if t == "meta":
            if a.get("name", "").lower() == "description": self.meta = a.get("content", "")
            if a.get("name", "").lower() == "viewport": self.viewport = True
        if t == "link" and "stylesheet" in a.get("rel", "").lower():
            self.counts["stylesheets"] += 1
            if a.get("href"): self.css_urls.append(a["href"])
        if t == "script":
            if a.get("src"): self.js_urls.append(a["src"])
            else: self.inline_js += 1
            self.in_script += 1
        if t == "style": self.inline_css += 1
        if t == "a" and a.get("href"): self.link_urls.append(a["href"])
        if t == "img" and a.get("src"):
            self.image_urls.append(a["src"])
            ext = Path(urlparse(a["src"]).path).suffix.lower().lstrip(".")
            if ext: self.image_formats.add(ext)
        for attr in ("class", "id", "style"):
            value = a.get(attr, "").lower()
            if any(k in value for k in ("mobile", "responsive", "viewport")): self.responsive.add(f"{attr}_hint")
        if "style" in a: self.inline_css += 1
    def handle_endtag(self, tag):
        if tag.lower() == "title": self.title_on = False
        if tag.lower() == "script" and self.in_script: self.in_script -= 1
    def handle_data(self, data):
        if self.title_on: self.title += data
        if not self.in_script and data.strip(): self.text_parts.append(data.strip())


def extract_features(html: bytes, original_url: str, css_texts: list[str] | None = None) -> dict:
    text = html.decode("utf-8", errors="replace")
    p = FeatureParser()
    try: p.feed(text)
    except Exception: pass
    host = urlparse(original_url).hostname or ""
    internal = external = 0
    for href in p.link_urls:
        if href.startswith(("#", "mailto:", "javascript:", "tel:")): continue
        target = urlparse(href)
        if not target.netloc or target.hostname == host: internal += 1
        else: external += 1
    css = "\n".join(css_texts or [])
    css_facts = {
        "background_colors": sorted(set(re.findall(r"background(?:-color)?\s*:\s*(#[0-9a-f]{3,8}|rgba?\([^)]*\)|[a-z]+)", css, re.I)))[:50],
        "font_families": sorted(set(re.findall(r"font-family\s*:\s*([^;}]+)", css, re.I)))[:50],
        "font_sizes": sorted(set(re.findall(r"font-size\s*:\s*([^;}]+)", css, re.I)))[:50],
        "media_query_count": len(re.findall(r"@media\b", css, re.I)),
        "flexbox": bool(re.search(r"display\s*:\s*(inline-)?flex", css, re.I)),
        "grid": bool(re.search(r"display\s*:\s*grid", css, re.I)),
        "border_usage": bool(re.search(r"\bborder(?:-\w+)?\s*:", css, re.I)),
        "shadow_usage": bool(re.search(r"box-shadow\s*:", css, re.I)),
        "animation_usage": bool(re.search(r"\banimation(?:-\w+)?\s*:", css, re.I)),
        "layout_properties": sorted(set(re.findall(r"\b(width|max-width|min-width|float|position|display|grid-template-columns|flex-direction)\s*:\s*([^;}]+)", css, re.I)))[:100],
    }
    evidence = []
    rules = [("table_based", bool(re.search(r"<table\b", text, re.I)), "HTML table element present"),
             ("responsive", "viewport" if p.viewport else None, "viewport meta tag"),
             ("flexbox", bool(re.search(r"display\s*:\s*(inline-)?flex", text + css, re.I)), "display:flex CSS evidence"),
             ("grid_based", bool(re.search(r"display\s*:\s*grid", text + css, re.I)), "display:grid CSS evidence"),
             ("media_queries", bool(re.search(r"@media\b", css, re.I)), "@media CSS rule")]
    for category, hit, why in rules:
        if hit: evidence.append({"category": category, "evidence": why, "confidence": "high"})
    if not evidence and p.counts["tables"] == 0 and not css:
        evidence.append({"category": "static_or_early_html", "evidence": "No CSS retrieved; limited HTML evidence", "confidence": "low"})
    libraries = []
    for name, pattern in (("jQuery", r"jquery(?:[-.]\d|\.min\.js)"), ("Bootstrap", r"bootstrap(?:\.min)?\.(?:css|js)"), ("React", r"react(?:\.production\.min)?\.js")):
        if re.search(pattern, text, re.I): libraries.append({"name": name, "confidence": "medium", "evidence": "resource name or source marker"})
    visible_text = " ".join(p.text_parts)
    language, language_confidence = p.document_language, ("declared" if p.document_language else None)
    if not language and visible_text:
        cyrillic = len(re.findall(r"[А-Яа-яЁёӨөҮү]", visible_text))
        if cyrillic > 20 and re.search(r"[ӨөҮү]", visible_text):
            language, language_confidence = "mn", "heuristic_medium"
    return {"page_title": " ".join(p.title.split()) or None, "meta_description": p.meta or None,
        **{f"{k}_count": v for k, v in p.counts.items()}, "text_length": len(visible_text),
        "html_size": len(html), "text_to_html_ratio": round(len(visible_text)/max(1,len(html)), 5),
        "internal_links": internal, "external_links": external, "doctype": p.doctype,
        "inline_css_count": p.inline_css, "inline_js_count": p.inline_js, "css_urls": p.css_urls,
        "js_urls": p.js_urls, "image_formats": sorted(p.image_formats), "viewport_present": p.viewport,
        "responsive_indicators": sorted(p.responsive), "design_evidence": evidence,
        "detected_libraries": libraries, "css_features": css_facts, "language": language, "language_confidence": language_confidence,
        "css_analysis_scope": "retrieved stylesheets only" if css else "no stylesheet text retrieved"}


def features_css_urls(html: bytes) -> list[str]:
    parser = FeatureParser()
    try:
        parser.feed(html.decode("utf-8", errors="replace"))
    except Exception:
        pass
    return parser.css_urls[:20]


def init_db(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path)
    db.executescript("""
    PRAGMA foreign_keys=ON;
    CREATE TABLE IF NOT EXISTS websites(website_id INTEGER PRIMARY KEY,domain TEXT NOT NULL,dataset_type TEXT NOT NULL CHECK(dataset_type IN ('global','mongolia')),website_name TEXT,country TEXT,industry TEXT,description TEXT,source_url TEXT,UNIQUE(dataset_type,domain));
    CREATE TABLE IF NOT EXISTS captures(capture_id INTEGER PRIMARY KEY,website_id INTEGER NOT NULL REFERENCES websites, timestamp TEXT NOT NULL,year INTEGER NOT NULL,original_url TEXT NOT NULL,archive_url TEXT NOT NULL,mime_type TEXT,status_code INTEGER,digest TEXT,content_length INTEGER,collection_status TEXT NOT NULL,html_path TEXT,UNIQUE(website_id,timestamp,original_url));
    CREATE TABLE IF NOT EXISTS page_features(feature_id INTEGER PRIMARY KEY,capture_id INTEGER NOT NULL UNIQUE REFERENCES captures,features_json TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS design_features(capture_id INTEGER PRIMARY KEY REFERENCES captures,features_json TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS current_sites(current_id INTEGER PRIMARY KEY,website_id INTEGER NOT NULL REFERENCES websites,collected_at TEXT NOT NULL,current_url TEXT,status_code INTEGER,features_json TEXT,collection_status TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS screenshots(capture_id INTEGER PRIMARY KEY REFERENCES captures,screenshot_path TEXT,width INTEGER,height INTEGER,captured_at TEXT NOT NULL,status TEXT NOT NULL,error TEXT);
    CREATE TABLE IF NOT EXISTS failures(id INTEGER PRIMARY KEY,website_id INTEGER,timestamp TEXT,stage TEXT NOT NULL,error TEXT NOT NULL,recorded_at TEXT NOT NULL);
    """)
    return db


def read_seed(path: Path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            dataset = row.get("dataset_type", "").strip().lower(); domain = row.get("domain", "").strip().lower()
            if dataset not in {"global", "mongolia"} or not domain or "://" in domain or "/" in domain:
                raise ValueError(f"Invalid seed row: {row}")
            yield {**row, "dataset_type": dataset, "domain": domain}


def collect(seed: Path, output: Path, user_agent: str, per_period: int = 4, include_html: bool = True,
            collect_current: bool = False, capture_screenshots: bool = False):
    output.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(filename=output / "collection.log", level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    db = init_db(output / "web_through_time.sqlite3")
    client = CDXCollector(user_agent)
    for site in read_seed(seed):
        cur = db.execute("INSERT INTO websites(domain,dataset_type,website_name,country,industry,description,source_url) VALUES(?,?,?,?,?,?,?) ON CONFLICT(dataset_type,domain) DO UPDATE SET website_name=excluded.website_name,country=excluded.country,industry=excluded.industry,description=excluded.description,source_url=excluded.source_url RETURNING website_id", (site["domain"],site["dataset_type"],site.get("website_name"),site.get("country"),site.get("industry"),site.get("description"),site.get("source_url")))
        wid = cur.fetchone()[0]; db.commit()
        if collect_current:
            current_url = "https://" + site["domain"]
            try:
                response = client.get(current_url)
                feats = extract_features(response.content, response.url) if response.status_code == 200 else {}
                db.execute("INSERT INTO current_sites(website_id,collected_at,current_url,status_code,features_json,collection_status) VALUES(?,?,?,?,?,?)",(wid,datetime.now(timezone.utc).isoformat(),response.url,response.status_code,json.dumps(feats,ensure_ascii=False),"ok" if response.status_code == 200 else f"http_{response.status_code}"))
                db.commit()
            except Exception as exc:
                LOG.exception("Current site collection failed for %s", site["domain"])
                db.execute("INSERT INTO current_sites(website_id,collected_at,current_url,collection_status) VALUES(?,?,?,?)",(wid,datetime.now(timezone.utc).isoformat(),current_url,"failed: "+str(exc))); db.commit()
        try:
            all_captures = client.query(site["domain"])
            selected, availability = choose_representatives(all_captures, per_period, site["dataset_type"])
            LOG.info("%s: %s CDX rows, %s selected; periods=%s", site["domain"],len(all_captures),len(selected),availability)
            for cap in selected:
                key = (wid,cap.timestamp,cap.original_url)
                exists = db.execute("SELECT capture_id,collection_status FROM captures WHERE website_id=? AND timestamp=? AND original_url=?",key).fetchone()
                if exists and exists[1] == "html_saved": continue
                try:
                    status, body = None, b""
                    html_path = None; collection_status = "metadata_only"
                    if include_html:
                        response = client.get(cap.raw_url)
                        status, body = response.status_code, response.content
                        collection_status = "html_saved" if status == 200 else f"html_http_{status}"
                        if status == 200:
                            digest = hashlib.sha256(body).hexdigest()
                            folder = output / site["dataset_type"] / (site.get("industry") or "uncategorized") / site["domain"] / cap.timestamp[:4]
                            folder.mkdir(parents=True, exist_ok=True); file = folder / f"{cap.timestamp}_{digest[:12]}.html"
                            if not file.exists(): file.write_bytes(body)
                            html_path = str(file.relative_to(output))
                    db.execute("INSERT INTO captures(website_id,timestamp,year,original_url,archive_url,mime_type,status_code,digest,content_length,collection_status,html_path) VALUES(?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(website_id,timestamp,original_url) DO UPDATE SET collection_status=excluded.collection_status,html_path=excluded.html_path", (wid,cap.timestamp,int(cap.timestamp[:4]),cap.original_url,cap.archive_url,cap.mime_type,status or cap.status_code,cap.digest,cap.content_length,collection_status,html_path))
                    row = db.execute("SELECT capture_id FROM captures WHERE website_id=? AND timestamp=? AND original_url=?",key).fetchone(); cid=row[0]
                    if body and status == 200:
                        css_texts = []
                        for href in features_css_urls(body):
                            css_url = urljoin(cap.original_url, href)
                            try:
                                archived_css = client.get(f"https://web.archive.org/web/{cap.timestamp}id_/{css_url}")
                                if archived_css.status_code == 200 and len(archived_css.content) <= 2_000_000:
                                    css_texts.append(archived_css.content.decode("utf-8", errors="replace"))
                            except Exception as css_error:
                                LOG.info("CSS unavailable %s: %s", css_url, css_error)
                        features = extract_features(body,cap.original_url,css_texts)
                        db.execute("INSERT OR REPLACE INTO page_features(capture_id,features_json) VALUES(?,?)",(cid,json.dumps(features,ensure_ascii=False)))
                        db.execute("INSERT OR REPLACE INTO design_features(capture_id,features_json) VALUES(?,?)",(cid,json.dumps({"evidence":features["design_evidence"],"css_scope":features["css_analysis_scope"]},ensure_ascii=False)))
                    db.commit()
                    if capture_screenshots:
                        try:
                            from playwright.sync_api import sync_playwright
                            folder = output / "screenshots" / site["dataset_type"] / (site.get("industry") or "uncategorized") / site["domain"] / cap.timestamp[:4]
                            folder.mkdir(parents=True, exist_ok=True)
                            shot = folder / f"{cap.timestamp}.png"
                            with sync_playwright() as playwright:
                                browser = playwright.chromium.launch()
                                page = browser.new_page(viewport={"width":1440,"height":1000})
                                page.goto(cap.raw_url, wait_until="domcontentloaded", timeout=60000)
                                dimensions = page.evaluate("() => ({width: document.documentElement.scrollWidth, height: document.documentElement.scrollHeight})")
                                page.screenshot(path=str(shot), full_page=True)
                                browser.close()
                            db.execute("INSERT OR REPLACE INTO screenshots(capture_id,screenshot_path,width,height,captured_at,status,error) VALUES(?,?,?,?,?,?,NULL)",(cid,str(shot.relative_to(output)),dimensions["width"],dimensions["height"],datetime.now(timezone.utc).isoformat(),"ok"))
                        except Exception as shot_error:
                            db.execute("INSERT OR REPLACE INTO screenshots(capture_id,captured_at,status,error) VALUES(?,?,?,?)",(cid,datetime.now(timezone.utc).isoformat(),"failed",str(shot_error)))
                            LOG.warning("Screenshot failed for %s %s: %s", site["domain"],cap.timestamp,shot_error)
                        db.commit()
                except Exception as exc:
                    LOG.exception("Failed %s %s",site["domain"],cap.timestamp)
                    db.execute("INSERT INTO failures(website_id,timestamp,stage,error,recorded_at) VALUES(?,?,?,?,?)",(wid,cap.timestamp,"capture",str(exc),datetime.now(timezone.utc).isoformat())); db.commit()
            (output / f"{site['dataset_type']}_{site['domain'].replace('.', '_')}_periods.json").write_text(json.dumps({"domain":site["domain"],"earliest":all_captures[0].timestamp if all_captures else None,"latest":all_captures[-1].timestamp if all_captures else None,"periods":availability},indent=2),encoding="utf-8")
        except Exception as exc:
            LOG.exception("CDX query failed for %s",site["domain"])
            db.execute("INSERT INTO failures(website_id,stage,error,recorded_at) VALUES(?,?,?,?)",(wid,"cdx",str(exc),datetime.now(timezone.utc).isoformat())); db.commit()
    db.close()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--seed",type=Path,default=ROOT/"data"/"websites_seed.csv")
    p.add_argument("--output",type=Path,default=ROOT/"data"/"web_through_time")
    p.add_argument("--user-agent",default="WebThroughTime/1.0 (research; provide contact in DA_USER_AGENT)")
    p.add_argument("--per-period",type=int,default=4)
    p.add_argument("--metadata-only",action="store_true")
    p.add_argument("--include-current",action="store_true",help="Also collect the live homepage into the separate current_sites table")
    p.add_argument("--screenshots",action="store_true",help="Capture selected replay pages (requires Playwright and Chromium)")
    a=p.parse_args()
    if a.per_period < 1: p.error("--per-period must be positive")
    collect(a.seed,a.output,a.user_agent,a.per_period,not a.metadata_only,a.include_current,a.screenshots)

if __name__ == "__main__": main()

