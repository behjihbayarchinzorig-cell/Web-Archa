"""Research methodology and dataset transparency."""
from datetime import datetime

import pandas as pd
import streamlit as st

import theme
from data_access.research_dataset import GLOBAL_PERIODS, MONGOLIA_PERIODS, dataset_summary, load_research_bundle

theme.apply("archive")
bundle = load_research_bundle()
summary = dataset_summary(bundle)
export = bundle.export_manifest
source_manifest = bundle.source_manifest
collected = source_manifest.get("collected_at")
collected_label = "not recorded"
if collected:
    try:
        collected_label = datetime.fromisoformat(collected.replace("Z", "+00:00")).strftime("%d %b %Y %H:%M UTC")
    except ValueError:
        collected_label = str(collected)

theme.header("RESEARCH & DATA", "Show the evidence and its boundaries",
             "Review what was collected, how records were sampled, what can be measured, and where the dataset is incomplete.")

st.markdown("## Dataset overview")
stats = st.columns(4)
stats[0].metric("Candidate domains", f"{summary['candidate_sites']:,}")
stats[1].metric("Capture metadata", f"{summary['capture_records']:,}")
stats[2].metric("HTML downloaded", f"{summary['html_downloads']:,}")
stats[3].metric("Page feature rows", f"{summary['page_feature_records']:,}")

overview = [
    {"Dataset": "Global", "Candidate domains": summary["candidate_global"], "Domains with archive rows": 0 if bundle.captures.empty else bundle.captures[bundle.captures["dataset_type"] == "global"]["domain"].nunique(), "Archive rows": summary["capture_records_global"]},
    {"Dataset": "Mongolia", "Candidate domains": summary["candidate_mongolia"], "Domains with archive rows": bundle.captures[bundle.captures["dataset_type"] == "mongolia"]["domain"].nunique() if not bundle.captures.empty else 0, "Archive rows": summary["capture_records_mongolia"]},
]
st.dataframe(overview, hide_index=True, use_container_width=True)

st.markdown("## Website registry and archive evidence")
registry = bundle.seed.copy()
if not registry.empty:
    if not bundle.captures.empty:
        dates = bundle.captures.groupby(["dataset_type", "domain"]).agg(
            **{"First capture in export": ("year", "min"), "Latest capture in export": ("year", "max"),
               "Capture rows": ("domain", "size")}
        ).reset_index()
        registry = registry.merge(dates, on=["dataset_type", "domain"], how="left")
    else:
        registry["First capture in export"] = pd.NA
        registry["Latest capture in export"] = pd.NA
        registry["Capture rows"] = 0
    registry["Archive evidence status"] = registry["Capture rows"].fillna(0).map(
        lambda n: "Wayback record in saved export" if n else "No record in saved export"
    )
    registry["Capture rows"] = registry["Capture rows"].fillna(0).astype(int)
    cols = ["dataset_type", "website_name", "domain", "industry", "Archive evidence status",
            "First capture in export", "Latest capture in export", "Capture rows", "source_url"]
    st.dataframe(registry[cols], column_config={"source_url": st.column_config.LinkColumn("Candidate source")},
                 hide_index=True, use_container_width=True)
    st.caption("Candidate inclusion, a documented founding date, and an observed first Wayback capture are separate fields. This saved bundle does not yet provide verified CDX status for every candidate.")
else:
    theme.empty_state("Registry is empty", "Add candidate websites to data/websites_seed.csv, with a source URL for each inclusion.")

st.markdown("## Sources and collection dates")
sources = source_manifest.get("sources", {})
source_rows = [
    {"Source": "Internet Archive Wayback CDX", "Purpose": "Historical capture timestamps and URLs", "Records": summary["capture_records"], "Collection date": collected_label},
]
if "common_crawl" in sources:
    source_rows.append({"Source": "Common Crawl", "Purpose": "Supplemental crawl index records", "Records": sources["common_crawl"].get("records", 0), "Collection date": str(sources["common_crawl"].get("collection", {}).get("name", "Recorded in manifest"))})
if "nso_1212" in sources:
    source_rows.append({"Source": "Mongolia National Statistics Office (1212.mn)", "Purpose": "National internet-use context", "Records": sources["nso_1212"].get("records", 0), "Collection date": collected_label})
if "data_mn" in sources:
    source_rows.append({"Source": "Data.mn / NSO", "Purpose": "Historical communications context", "Records": sources["data_mn"].get("records", 0), "Collection date": collected_label})
st.dataframe(source_rows, hide_index=True, use_container_width=True)
st.caption("Context series describe national infrastructure and access. They are not counts of websites or page-level technology use.")

st.markdown("## Collection and sampling method")
st.markdown(
    "1. Maintain a curated CSV seed with dataset classification, domain, industry, and source URL.\n"
    "2. Query Wayback CDX for HTML responses with HTTP 200 and page through available records.\n"
    "3. Identify digest duplicates and select up to four representative captures per available period, retaining earliest and latest records.\n"
    "4. Save selected archive metadata and HTML locally; extract page structure and design features only from retrieved content.\n"
    "5. Keep live-site observations separate from historical captures. The interface reads processed files and does not scrape when opened."
)
st.caption(f"The current saved reference bundle reports its source collection time as {collected_label}. The recent Web Through Time export contains metadata only.")

st.markdown("## Feature definitions and readiness")
definitions = [
    {"Feature family": "Page structure", "Planned measures": "Headings, paragraphs, links, forms, tables, navigation, semantic elements", "Current status": "No downloaded HTML"},
    {"Feature family": "Design", "Planned measures": "Viewport, media queries, layout properties, colors, fonts, borders, shadows", "Current status": "No retrieved archived CSS"},
    {"Feature family": "Technology", "Planned measures": "Scripts, stylesheets, libraries and frameworks with evidence/confidence", "Current status": "No page feature rows"},
    {"Feature family": "Content", "Planned measures": "Visible text length, internal/external links, text-to-HTML ratio", "Current status": "No downloaded HTML"},
]
st.dataframe(definitions, hide_index=True, use_container_width=True)

st.markdown("## Data quality and limitations")
limit1, limit2 = st.columns(2, gap="large")
with limit1:
    st.markdown("### What the archive records mean")
    st.write("A recorded capture proves that the archive indexed that URL and timestamp. A missing period means the current export contains no indexed record for that group; it does not prove the website did not exist or was offline.")
    st.write("The source bundle is limited to `1212.mn` and `data.mn` for Wayback. It does not yet support representative global-versus-Mongolia technology comparisons.")
with limit2:
    st.markdown("### Known gaps")
    st.write("Global capture rows: 0. Archived HTML downloads in this export: 0. Extracted page features: 0. Screenshot records: 0.")
    st.write("The historical seed list is a candidate set. Its inclusion rationale and authoritative directory references need further documentation before analytical claims are drawn.")

if export.get("limitation"):
    theme.note(str(export["limitation"]), warn=True)

st.markdown("## Research periods")
period_rows = ([{"Dataset": "Global", "Period": p, "Coverage rule": "Global research bins; no backfilling"} for p in GLOBAL_PERIODS]
               + [{"Dataset": "Mongolia", "Period": p, "Coverage rule": "M1–M5 national chronology; no backfilling"} for p in MONGOLIA_PERIODS])
st.dataframe(period_rows, hide_index=True, use_container_width=True)

with st.expander("Files used by the research pages"):
    st.code("""data/websites_seed.csv
data/reference/wayback_captures.json
data/reference/commoncrawl_captures.json
data/reference/nso_internet_users.csv
data/reference/telecommunications-national-en.csv
data/web_through_time/wayback_capture_metadata.csv
data/web_through_time/wayback_representative_captures.csv
data/web_through_time/wayback_export_manifest.json""", language="text")
    st.write("See `collector/web_through_time.py` for the reproducible collector and `supabase/migrations/0004_web_through_time.sql` for the normalized research schema.")

