"""
Glue between the pages and the data sources.

Pages never talk to Supabase or the Internet Archive directly; they call the functions here,
which return a `Loaded` object with one of four honest states:

  live            real rows from the database
  preview         sample data, only while the "UI preview" switch is on (every page shows a banner)
  not_configured  no database credentials yet
  error           the database was configured but could not be read (message says why)

Live Wayback queries do not need the database: they run from the user's own machine.
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any

import pandas as pd
import streamlit as st

from config import load_frontend_settings
from core.commoncrawl import CommonCrawlClient
from core.data_mn import fetch_telecommunications
from core.nso1212 import NSOClient
from core.text_utils import decode_html, extract_text
from core.wayback import Capture, WaybackClient, WaybackError
from data_access import queries, sample_data
from data_access.supabase_rest import DataAccessError, SupabaseReader


@dataclass
class Loaded:
    data: Any = None
    state: str = "not_configured"
    message: str = ""

    @property
    def ok(self) -> bool:
        return self.state in ("live", "preview")


NOT_CONFIGURED = ("No database is connected yet. Add SUPABASE_URL and SUPABASE_ANON_KEY to the Streamlit "
                  "secrets (see the README). Until then this page has nothing real to show.")


def preview_on() -> bool:
    return bool(st.session_state.get("preview", False))


@st.cache_resource
def _reader_and_state() -> tuple[SupabaseReader | None, str, str]:
    settings = load_frontend_settings()
    if not settings.database_configured:
        return None, "not_configured", NOT_CONFIGURED
    try:
        return SupabaseReader(settings.supabase_url, settings.supabase_anon_key), "live", ""
    except ValueError as error:
        return None, "error", str(error)


def _run(live, sample) -> Loaded:
    if preview_on():
        return Loaded(sample(), "preview")
    reader, state, message = _reader_and_state()
    if reader is None:
        return Loaded(None, state, message)
    try:
        return Loaded(live(reader), "live")
    except DataAccessError as error:
        return Loaded(None, "error", str(error))


# -- cached live queries (the leading underscore tells Streamlit not to hash the reader) ----------
@st.cache_data(ttl=300, show_spinner=False)
def _domains(_reader): return queries.fetch_domains(_reader)
@st.cache_data(ttl=120, show_spinner=False)
def _counts(_reader): return queries.fetch_counts(_reader)
@st.cache_data(ttl=120, show_spinner=False)
def _latest_run(_reader): return queries.fetch_latest_run(_reader)
@st.cache_data(ttl=120, show_spinner=False)
def _events(_reader): return queries.fetch_events(_reader)
@st.cache_data(ttl=120, show_spinner=False)
def _history(_reader, domain_id: int): return queries.fetch_domain_history(_reader, domain_id)
@st.cache_data(ttl=600, show_spinner=False)
def _table(_reader, table: str, columns: str): return queries.fetch_table(_reader, table, columns)


def domains() -> Loaded: return _run(_domains, sample_data.domains)
def counts() -> Loaded: return _run(_counts, sample_data.counts)
def latest_run() -> Loaded: return _run(_latest_run, sample_data.latest_run)
def events() -> Loaded: return _run(_events, sample_data.events)
def history(domain_id: int) -> Loaded: return _run(lambda r: _history(r, domain_id), lambda: sample_data.domain_history(domain_id))


def table(name: str, columns: str) -> Loaded:
    """(DataFrame, truncated) for a whole table; used by the Research Lab."""
    samples = {"archive_captures": sample_data.archive_captures, "snapshots": sample_data.snapshots,
               "changes": sample_data.changes}
    return _run(lambda r: _table(r, name, columns), lambda: (samples[name](), False))


def show_preview_banner_if_needed() -> None:
    import theme
    if preview_on():
        theme.preview_banner(sample_data.NOTICE)


# -- Internet Archive ---------------------------------------------------------------------------
@st.cache_resource
def wayback_client() -> WaybackClient:
    return WaybackClient(user_agent=load_frontend_settings().user_agent, cache_dir=".cache/wayback")


MATCH_TYPES = {"Domain and subdomains": "domain", "Exact URL": "exact", "URL prefix": "prefix"}


def retrieve_captures(domain: str, *, match_type: str = "domain", year_from: int | None = None,
                      year_to: int | None = None, only_ok: bool = False, html_only: bool = False,
                      collapse: str | None = "timestamp:6", limit: int = 5000) -> tuple[list[Capture], str | None]:
    """Query the CDX index. Returns (captures, error message). Empty list = nothing in the index."""
    try:
        captures = wayback_client().query(
            domain, match_type=match_type, year_from=year_from, year_to=year_to,
            statuses=[200] if only_ok else None, mime_type="text/html" if html_only else None,
            collapse=collapse, limit=limit)
        return captures, None
    except WaybackError as error:
        return [], f"The Internet Archive could not be queried: {error}"


def store_captures(domain: str, captures: list[Capture], settings: dict) -> None:
    st.session_state["captures"] = {"domain": domain, "captures": captures, "settings": settings,
                                    "retrieved_at": pd.Timestamp.now(tz="UTC")}


def loaded_captures() -> dict | None:
    return st.session_state.get("captures")


@st.cache_data(ttl=86400, show_spinner=False)
def archived_text(timestamp: str, url: str) -> dict:
    """Download one archived page and reduce it to text. Never raises; reports problems in 'error'."""
    try:
        status, content, charset = wayback_client().fetch_snapshot(timestamp, url)
    except WaybackError as error:
        return {"status": None, "title": "", "text": "", "error": str(error)}
    if status != 200:
        return {"status": status, "title": "", "text": "",
                "error": f"The archive answered HTTP {status} for this capture."}
    if content[:5] == b"%PDF-":
        return {"status": status, "title": "", "text": "", "error": "This capture is a PDF, not an HTML page."}
    page = extract_text(decode_html(content, charset))
    if not page.text.strip():
        return {"status": status, "title": page.title, "text": "",
                "error": "No readable text was found (the page may be built with scripts or images)."}
    return {"status": status, "title": page.title, "text": page.text, "error": None}


def check_wayback() -> tuple[bool, str]:
    """One tiny real query to see whether the CDX API answers right now."""
    started = time.monotonic()
    try:
        wayback_client().query("archive.org", match_type="exact", limit=1, use_cache=False)
        return True, f"Reachable ({time.monotonic() - started:.1f} s)"
    except WaybackError as error:
        return False, str(error)


# -- Common Crawl ----------------------------------------------------------------------------
@st.cache_resource
def commoncrawl_client() -> CommonCrawlClient:
    return CommonCrawlClient(user_agent=load_frontend_settings().user_agent)


@st.cache_data(ttl=86400, show_spinner=False)
def commoncrawl_collections() -> list[dict]:
    return commoncrawl_client().collections()


@st.cache_data(ttl=86400, show_spinner=False)
def retrieve_commoncrawl(domain: str, collection_id: str, limit: int = 5000):
    return commoncrawl_client().query(domain, collection_id, limit=limit)


# -- Mongolia context datasets (read live, cached briefly by Streamlit; never written to Supabase) --
@st.cache_resource
def nso_client() -> NSOClient:
    return NSOClient(user_agent=load_frontend_settings().user_agent)


@st.cache_data(ttl=86400, show_spinner=False)
def nso_internet_users():
    return nso_client().fetch_internet_users()


@st.cache_data(ttl=86400, show_spinner=False)
def data_mn_telecom():
    return fetch_telecommunications(user_agent=load_frontend_settings().user_agent)
