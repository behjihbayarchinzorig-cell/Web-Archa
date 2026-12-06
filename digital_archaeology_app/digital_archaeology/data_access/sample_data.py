"""
SAMPLE DATA FOR UI PREVIEW ONLY.

Everything here is invented so the layouts can be judged before a database is connected.
It is never loaded unless the user switches on "UI preview with sample data", and every page
shows a banner while it is on. Domains use the reserved .invalid suffix, which can never be
a real website. Nothing here represents Mongolian websites, archives or statistics.
"""
from __future__ import annotations

import pandas as pd

from data_access.queries import DOMAIN_COLUMNS, EVENT_COLUMNS, EVENT_TYPES

NOTICE = ("SAMPLE DATA. These numbers and records are invented to preview the layout. "
          "They are not live statistics and not real websites.")

_DOMAINS = [
    ("sample-gov-1.invalid", "Sample Government Portal", "government", "mn"),
    ("sample-news-1.invalid", "Sample News Daily", "news_media", "mn"),
    ("sample-news-2.invalid", "Sample News Weekly", "news_media", "en"),
    ("sample-uni-1.invalid", "Sample University", "education", "mn"),
    ("sample-tech-1.invalid", "Sample Tech Company", "technology", "en"),
    ("sample-culture-1.invalid", "Sample Heritage Society", "culture_heritage", "mn"),
]


def _now() -> pd.Timestamp:
    return pd.Timestamp.now(tz="UTC").floor("h")


def domains() -> pd.DataFrame:
    now = _now()
    rows = [{"id": i + 1, "domain_name": n, "display_name": d, "category": c, "language": l, "country": "MN",
             "source_url": "https://example.invalid/sample-directory", "monitoring_enabled": i != 5,
             "collection_interval_hours": 12, "last_collected_at": now - pd.Timedelta(hours=3 + i),
             "created_at": now - pd.Timedelta(days=120 - 18 * i)} for i, (n, d, c, l) in enumerate(_DOMAINS)]
    return pd.DataFrame(rows, columns=DOMAIN_COLUMNS)


def events() -> pd.DataFrame:
    now, rows = _now(), []
    for i in range(40):
        domain = _DOMAINS[i % len(_DOMAINS)]
        kind = EVENT_TYPES[i % len(EVENT_TYPES)]
        rows.append({"occurred_at": now - pd.Timedelta(hours=7 + 17 * i), "domain": domain[0], "category": domain[2],
                     "event_type": kind,
                     "source": "Wayback CDX" if kind == "ARCHIVE DISCOVERY" else "Website monitor",
                     "description": f"SAMPLE: preview of a {kind.lower()} entry.",
                     "link": "https://example.invalid/sample"})
    return pd.DataFrame(rows, columns=EVENT_COLUMNS)


def counts() -> dict:
    return {"monitored_domains": 5, "domains": 6, "archive_captures": 1840, "snapshots": 960, "changes": 85}


def latest_run() -> dict:
    return {"finished_at": (_now() - pd.Timedelta(hours=3)).isoformat(), "execution_status": "success"}


def archive_captures() -> pd.DataFrame:
    rows = []
    for d in range(1, 7):
        for year in range(1999, 2025):
            for k in range(((d + year) % 5) * 2):
                rows.append({"domain_id": d, "archive_timestamp": pd.Timestamp(year=year, month=1 + k % 12, day=15, tz="UTC")})
    return pd.DataFrame(rows)


def snapshots() -> pd.DataFrame:
    now, rows = _now(), []
    for i in range(240):
        rows.append({"domain_id": i % 5 + 1, "collected_at": now - pd.Timedelta(hours=12 * i),
                     "language": _DOMAINS[i % 5][3], "extraction_status": "timeout" if i % 23 == 0 else "ok"})
    return pd.DataFrame(rows)


def changes() -> pd.DataFrame:
    now, rows = _now(), []
    for i in range(36):
        rows.append({"domain_id": i % 5 + 1, "detected_at": now - pd.Timedelta(hours=19 * i),
                     "change_type": ["content_change", "new_page", "restored_access"][i % 3]})
    return pd.DataFrame(rows)


def domain_history(domain_id: int) -> dict[str, pd.DataFrame]:
    snaps, chg, arc = snapshots(), changes(), archive_captures()
    pick = lambda df: df[df["domain_id"] == domain_id].reset_index(drop=True)
    snaps = pick(snaps).assign(page_url="https://example.invalid/sample", http_status=200)
    return {"snapshots": snaps.head(50), "changes": pick(chg).head(50), "archive": pick(arc)}
