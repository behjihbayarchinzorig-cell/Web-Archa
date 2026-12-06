"""
Read queries the pages use. Each returns a DataFrame (or small dict) and raises DataAccessError.

EVENT_TYPES are the five kinds of entries in the Observatory live feed. Only genuine rows
from the database become events:
  NEW PAGE, CONTENT CHANGE, RESTORED ACCESS  <- changes table (our own monitoring)
  COLLECTION FAILURE                         <- snapshots whose request did not succeed
  ARCHIVE DISCOVERY                          <- archive_captures (historical evidence)
"""
from __future__ import annotations

import pandas as pd

from data_access.supabase_rest import SupabaseReader

EVENT_TYPES = ["NEW PAGE", "CONTENT CHANGE", "ARCHIVE DISCOVERY", "COLLECTION FAILURE", "RESTORED ACCESS"]
CHANGE_LABELS = {"new_page": "NEW PAGE", "content_change": "CONTENT CHANGE", "restored_access": "RESTORED ACCESS"}
FAILED = "(failed,timeout,blocked_by_robots)"
EVENT_COLUMNS = ["occurred_at", "domain", "category", "event_type", "source", "description", "link"]
DOMAIN_COLUMNS = ["id", "domain_name", "display_name", "category", "language", "country", "source_url",
                  "monitoring_enabled", "collection_interval_hours", "last_collected_at", "created_at"]

SOURCE_LABELS = {"wayback": "Wayback CDX", "common_crawl": "Common Crawl"}


def _to_dt(series: pd.Series) -> pd.Series:
    return pd.to_datetime(series, utc=True, errors="coerce")


def fetch_domains(reader: SupabaseReader) -> pd.DataFrame:
    rows = reader.select("domains", order="domain_name.asc", limit=5000)
    df = pd.DataFrame(rows, columns=DOMAIN_COLUMNS) if rows else pd.DataFrame(columns=DOMAIN_COLUMNS)
    for col in ("last_collected_at", "created_at"):
        df[col] = _to_dt(df[col])
    return df


def fetch_counts(reader: SupabaseReader) -> dict:
    return {
        "monitored_domains": reader.count("domains", {"monitoring_enabled": "eq.true"}),
        "domains": reader.count("domains"),
        "archive_captures": reader.count("archive_captures"),
        "snapshots": reader.count("snapshots"),
        "changes": reader.count("changes"),
    }


def fetch_latest_run(reader: SupabaseReader) -> dict | None:
    rows = reader.select("collection_runs", filters={"execution_status": "in.(success,partial)"},
                         order="finished_at.desc", limit=1)
    return rows[0] if rows else None


def fetch_events(reader: SupabaseReader, per_type_limit: int = 150) -> pd.DataFrame:
    """Merge the real events of all five types into one table, newest first."""
    domains = {d["id"]: d for d in reader.select("domains", columns="id,domain_name,category", limit=5000)}

    def who(domain_id):
        d = domains.get(domain_id, {})
        return d.get("domain_name", "unknown"), d.get("category")

    events: list[dict] = []

    changes = reader.select("changes", order="detected_at.desc", limit=per_type_limit)
    snap_ids = {c["current_snapshot_id"] for c in changes}
    snaps = {}
    if snap_ids:
        snaps = {s["id"]: s for s in reader.select(
            "snapshots", columns="id,page_url,http_status",
            filters={"id": "in.(" + ",".join(map(str, sorted(snap_ids))) + ")"}, limit=len(snap_ids))}
    for c in changes:
        domain, category = who(c["domain_id"])
        snap = snaps.get(c["current_snapshot_id"], {})
        similarity = c.get("similarity_score")
        detail = f" Text similarity to the previous snapshot: {float(similarity):.0%}." if similarity is not None else ""
        description = {
            "new_page": "First snapshot of a page on an already monitored domain.",
            "content_change": "The extracted text differs from the previous snapshot.",
            "restored_access": "The page responded again after an unsuccessful visit.",
        }.get(c["change_type"], c["change_type"]) + detail
        events.append({"occurred_at": c["detected_at"], "domain": domain, "category": category,
                       "event_type": CHANGE_LABELS.get(c["change_type"], c["change_type"].upper()),
                       "source": "Website monitor", "description": description, "link": snap.get("page_url")})

    for s in reader.select("snapshots", filters={"extraction_status": "in" + FAILED},
                           order="collected_at.desc", limit=per_type_limit):
        domain, category = who(s["domain_id"])
        status = s["extraction_status"].replace("_", " ")
        http = f" (HTTP {s['http_status']})" if s.get("http_status") else ""
        events.append({"occurred_at": s["collected_at"], "domain": domain, "category": category,
                       "event_type": "COLLECTION FAILURE", "source": "Website monitor",
                       "description": f"Request not successful: {status}{http}. This is an observation, not proof the page is gone.",
                       "link": s["page_url"]})

    for a in reader.select("archive_captures", order="discovered_at.desc", limit=per_type_limit):
        domain, category = who(a["domain_id"])
        captured = str(a["archive_timestamp"])[:10]
        events.append({"occurred_at": a["discovered_at"], "domain": domain, "category": category,
                       "event_type": "ARCHIVE DISCOVERY", "source": SOURCE_LABELS.get(a["archive_source"], a["archive_source"]),
                       "description": f"Archive record captured on {captured} was added to the database (historical evidence).",
                       "link": a["archived_url"]})

    df = pd.DataFrame(events, columns=EVENT_COLUMNS)
    df["occurred_at"] = _to_dt(df["occurred_at"])
    return df.sort_values("occurred_at", ascending=False).reset_index(drop=True)


def fetch_domain_history(reader: SupabaseReader, domain_id: int) -> dict[str, pd.DataFrame]:
    snapshots = reader.select("snapshots", filters={"domain_id": f"eq.{domain_id}"},
                              columns="id,page_url,collected_at,http_status,extraction_status,language",
                              order="collected_at.desc", limit=200)
    changes = reader.select("changes", filters={"domain_id": f"eq.{domain_id}"},
                            columns="id,detected_at,change_type,similarity_score",
                            order="detected_at.desc", limit=200)
    archive = reader.select("archive_captures", filters={"domain_id": f"eq.{domain_id}"},
                            columns="archive_timestamp", limit=20000)
    out = {"snapshots": pd.DataFrame(snapshots), "changes": pd.DataFrame(changes), "archive": pd.DataFrame(archive)}
    for name, col in (("snapshots", "collected_at"), ("changes", "detected_at"), ("archive", "archive_timestamp")):
        if col in out[name]:
            out[name][col] = _to_dt(out[name][col])
    return out


def fetch_table(reader: SupabaseReader, table: str, columns: str, max_rows: int = 20000) -> tuple[pd.DataFrame, bool]:
    """A whole table (up to max_rows) for the Research Lab. Returns (DataFrame, truncated)."""
    rows, truncated = reader.select_all(table, columns=columns, max_rows=max_rows)
    return pd.DataFrame(rows), truncated
