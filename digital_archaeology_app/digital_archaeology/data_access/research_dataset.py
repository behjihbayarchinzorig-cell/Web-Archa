"""Local, processed research datasets used by Web Through Time pages.

The interface reads these prepared files and never scrapes the Wayback Machine on page load.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
PERIODS = [
    "1990-1999 Early Web",
    "2000-2009 Web 2.0",
    "2010-2015 Mobile and social web",
    "2016-2020 Modern web platforms",
    "2021-2026 Contemporary web",
]


@dataclass(frozen=True)
class ResearchBundle:
    seed: pd.DataFrame
    captures: pd.DataFrame
    export_manifest: dict
    source_manifest: dict


def load_research_bundle(root: Path = ROOT) -> ResearchBundle:
    seed_path = root / "data" / "websites_seed.csv"
    captures_path = root / "data" / "web_through_time" / "wayback_capture_metadata.csv"
    export_path = root / "data" / "web_through_time" / "wayback_export_manifest.json"
    source_path = root / "data" / "reference" / "manifest.json"

    seed = pd.read_csv(seed_path, dtype=str).fillna("") if seed_path.exists() else pd.DataFrame(
        columns=["dataset_type", "domain", "website_name", "country", "industry", "description", "source_url"])
    captures = pd.read_csv(captures_path, dtype=str).fillna("") if captures_path.exists() else pd.DataFrame(
        columns=["dataset_type", "domain", "website_name", "country", "industry", "timestamp", "year",
                 "research_period", "original_url", "archive_url", "mime_type", "status_code", "digest",
                 "content_length", "representative_selected", "html_file", "feature_status"])
    for column in ("year", "content_length", "status_code"):
        if column in captures:
            captures[column] = pd.to_numeric(captures[column], errors="coerce")
    if "representative_selected" in captures:
        captures["representative_selected"] = captures["representative_selected"].astype(str).str.lower().eq("true")
    return ResearchBundle(seed, captures, _json(export_path), _json(source_path))


def _json(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def capture_counts(bundle: ResearchBundle, dataset: str | None = None) -> pd.DataFrame:
    data = bundle.captures
    if dataset:
        data = data[data["dataset_type"] == dataset]
    if data.empty:
        return pd.DataFrame(columns=["dataset_type", "research_period", "records"])
    return (data.groupby(["dataset_type", "research_period"], dropna=False)
            .size().rename("records").reset_index())


def coverage_matrix(bundle: ResearchBundle) -> pd.DataFrame:
    """Counts of indexed records by dataset and research period; a 0 is archive coverage only."""
    index = pd.MultiIndex.from_product([["global", "mongolia"], PERIODS], names=["dataset_type", "research_period"])
    counts = bundle.captures.groupby(["dataset_type", "research_period"]).size() if not bundle.captures.empty else pd.Series(dtype=int)
    matrix = counts.reindex(index, fill_value=0).rename("capture records").reset_index()
    return matrix


def dataset_summary(bundle: ResearchBundle) -> dict:
    seed_counts = bundle.seed["dataset_type"].value_counts().to_dict() if "dataset_type" in bundle.seed else {}
    capture_counts_by_dataset = bundle.captures["dataset_type"].value_counts().to_dict() if "dataset_type" in bundle.captures else {}
    actual_sites = bundle.captures["domain"].nunique() if "domain" in bundle.captures else 0
    sampled = int(bundle.captures["representative_selected"].sum()) if "representative_selected" in bundle.captures else 0
    return {
        "candidate_sites": int(len(bundle.seed)),
        "candidate_global": int(seed_counts.get("global", 0)),
        "candidate_mongolia": int(seed_counts.get("mongolia", 0)),
        "capture_records": int(len(bundle.captures)),
        "capture_records_global": int(capture_counts_by_dataset.get("global", 0)),
        "capture_records_mongolia": int(capture_counts_by_dataset.get("mongolia", 0)),
        "websites_with_capture_metadata": int(actual_sites),
        "representative_records": sampled,
        "html_downloads": int(bundle.export_manifest.get("html_downloads", 0)),
        "page_feature_records": int(bundle.export_manifest.get("page_feature_records", 0)),
    }
