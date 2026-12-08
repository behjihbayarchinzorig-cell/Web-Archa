"""Fetch a small, reproducible Wayback CDX sample for every registry domain.

The query keeps one HTML capture per year, then saves the earliest, middle, and
latest representative captures in each dataset-specific research period. It
updates the local CSV/JSON research artifacts and never downloads archived HTML.
"""
from __future__ import annotations

import argparse
import csv
import json
import logging
from datetime import datetime, timezone
from pathlib import Path

from collector.web_through_time import CDXCollector, choose_representatives, read_seed

ROOT = Path(__file__).resolve().parents[1]
CAPTURE_FIELDS = [
    "dataset_type", "domain", "website_name", "country", "industry", "timestamp", "year",
    "research_period", "original_url", "archive_url", "mime_type", "status_code", "digest",
    "content_length", "representative_selected", "html_file", "feature_status",
]
GLOBAL_PERIODS = ((1990, 1999, "1990-1999 Early Web"), (2000, 2009, "2000-2009 Web 2.0"),
                  (2010, 2015, "2010-2015 Mobile and social web"),
                  (2016, 2020, "2016-2020 Modern web platforms"),
                  (2021, 2026, "2021-2026 Contemporary web"))
MONGOLIA_PERIODS = ((1996, 2000, "M1 · 1996–2000 Pioneer era"),
                    (2001, 2007, "M2 · 2001–2007 Institutionalization"),
                    (2008, 2013, "M3 · 2008–2013 Broadband and news portals"),
                    (2014, 2019, "M4 · 2014–2019 Mobile-first transition"),
                    (2020, 2026, "M5 · 2020–2026 Digital government and platforms"))


def period_for(year: int, dataset: str) -> str:
    for start, end, label in MONGOLIA_PERIODS if dataset == "mongolia" else GLOBAL_PERIODS:
        if start <= year <= end:
            return label
    return "Outside research periods"


def read_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def write_csv(path: Path, fields: list[str], rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def collect(seed_path: Path, output: Path, delay: float, max_domains: int | None) -> None:
    sites = list(read_seed(seed_path))
    if max_domains:
        sites = sites[:max_domains]
    capture_path = output / "wayback_capture_metadata.csv"
    seed_rows = read_csv(seed_path)
    existing = read_csv(capture_path)
    capture_map = {(r["dataset_type"], r["domain"], r["timestamp"], r["original_url"]): r for r in existing}
    existing_domains = {(r["dataset_type"], r["domain"]) for r in existing}
    results = []
    client = CDXCollector(
        user_agent="WebThroughTime/1.0 (historical research metadata; contact: web-through-time project)",
        delay=delay, timeout=60, retries=3,
    )

    for number, site in enumerate(sites, 1):
        domain = site["domain"]
        try:
            captures = client.query(domain)
            selected, availability = choose_representatives(captures, per_period=3, dataset_type=site["dataset_type"])
            results.append({
                "dataset_type": site["dataset_type"], "domain": domain, "query_status": "SUCCESS_WITH_ROWS" if captures else "SUCCESS_NO_ROWS",
                "indexed_years": ",".join(sorted({capture.timestamp[:4] for capture in captures})),
                "indexed_rows_after_annual_collapse": len(captures), "selected_rows": len(selected),
                "earliest_capture": captures[0].timestamp if captures else "",
                "latest_capture": captures[-1].timestamp if captures else "",
                "checked_at": datetime.now(timezone.utc).isoformat(), "error": "",
            })
            for capture in selected:
                year = int(capture.timestamp[:4])
                row = {
                    **site, "timestamp": capture.timestamp, "year": year,
                    "research_period": period_for(year, site["dataset_type"]),
                    "original_url": capture.original_url, "archive_url": capture.archive_url,
                    "mime_type": capture.mime_type or "", "status_code": capture.status_code or 200,
                    "digest": capture.digest or "", "content_length": capture.content_length or "",
                    "representative_selected": "true", "html_file": "",
                    "feature_status": "metadata_only; annual CDX sample; archived HTML not downloaded",
                }
                key = (site["dataset_type"], domain, capture.timestamp, capture.original_url)
                capture_map[key] = row
            print(f"[{number}/{len(sites)}] {domain}: {len(captures)} annual records, {len(selected)} selected", flush=True)
        except Exception as exc:
            results.append({
                "dataset_type": site["dataset_type"], "domain": domain, "query_status": "FAILED",
                "indexed_years": "", "indexed_rows_after_annual_collapse": 0, "selected_rows": 0,
                "earliest_capture": "", "latest_capture": "",
                "checked_at": datetime.now(timezone.utc).isoformat(), "error": str(exc),
            })
            logging.exception("CDX query failed for %s", domain)
            print(f"[{number}/{len(sites)}] {domain}: query failed: {exc}", flush=True)

    updated_seed = []
    result_by_domain = {(r["dataset_type"], r["domain"]): r for r in results}
    for site in seed_rows:
        key = (site["dataset_type"], site["domain"])
        result = result_by_domain.get(key)
        if result:
            site["cdx_query_status"] = result["query_status"]
            if result["query_status"] == "SUCCESS_WITH_ROWS":
                site["first_archived_capture"] = result["earliest_capture"]
                site["latest_archived_capture"] = result["latest_capture"]
                site["verified_years"] = result["indexed_years"]
                site["verification_status"] = "VERIFIED_CDX"
                site["verification_note"] = f"Wayback CDX queried {result['checked_at']}; {result['indexed_rows_after_annual_collapse']} annual records; {result['selected_rows']} representative records saved."
            elif result["query_status"] == "SUCCESS_NO_ROWS" and key not in existing_domains:
                site["first_archived_capture"] = ""
                site["latest_archived_capture"] = ""
                site["verified_years"] = ""
                site["verification_status"] = "FOUNDING_DATE_ONLY" if site.get("founding_date_documented") else "EXPECTED_WINDOW"
                site["verification_note"] = f"CDX query succeeded {result['checked_at']} with no qualifying HTTP 200 HTML captures. This does not establish that the site was offline."
            elif result["query_status"] == "FAILED":
                site["verification_note"] = f"Latest CDX attempt failed; prior verification state retained. {result['error']}"
        updated_seed.append(site)

    write_csv(capture_path, CAPTURE_FIELDS, list(capture_map.values()))
    write_csv(output / "wayback_registry_cdx_results.csv", list(results[0].keys()) if results else [], results)
    write_csv(seed_path, list(updated_seed[0].keys()) if updated_seed else [], updated_seed)
    manifest_path = output / "wayback_export_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {}
    manifest.update({
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source": "Internet Archive Wayback CDX API",
        "registry_domains_queried": len(results),
        "registry_domains_with_captures": sum(r["query_status"] == "SUCCESS_WITH_ROWS" for r in results),
        "registry_domains_no_matching_captures": sum(r["query_status"] == "SUCCESS_NO_ROWS" for r in results),
        "registry_domains_query_failed": sum(r["query_status"] == "FAILED" for r in results),
        "records": len(capture_map),
        "html_downloads": 0,
        "page_feature_records": 0,
        "collection_method": "CDX HTML status 200; collapse to one record per year; select up to three representative years per dataset-specific period; metadata only.",
    })
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: manifest[k] for k in (
        "registry_domains_queried", "registry_domains_with_captures",
        "registry_domains_no_matching_captures", "registry_domains_query_failed", "records",
    )}, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=Path, default=ROOT / "data" / "websites_seed.csv")
    parser.add_argument("--output", type=Path, default=ROOT / "data" / "web_through_time")
    parser.add_argument("--delay", type=float, default=1.5)
    parser.add_argument("--max-domains", type=int)
    args = parser.parse_args()
    collect(args.seed, args.output, args.delay, args.max_domains)


if __name__ == "__main__":
    main()

