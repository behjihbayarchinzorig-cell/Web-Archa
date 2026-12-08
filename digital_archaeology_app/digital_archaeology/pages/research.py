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
export_collected = export.get("generated_at")
wayback_collected_label = collected_label
if export_collected:
    try:
        wayback_collected_label = datetime.fromisoformat(str(export_collected).replace("Z", "+00:00")).strftime("%d %b %Y %H:%M UTC")
    except ValueError:
        wayback_collected_label = str(export_collected)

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
    filters = st.columns(3)
    dataset_filter = filters[0].selectbox("Dataset", ["All", "Global", "Mongolia"], key="registry_dataset")
    priority_filter = filters[1].selectbox("Priority", ["All"] + sorted(registry["research_priority"].dropna().unique()), key="registry_priority")
    status_filter = filters[2].selectbox("CDX status", ["All"] + sorted(registry["verification_status"].dropna().unique()), key="registry_status")
    visible = registry.copy()
    if dataset_filter != "All":
        visible = visible[visible["dataset_type"] == dataset_filter.lower()]
    if priority_filter != "All":
        visible = visible[visible["research_priority"] == priority_filter]
    if status_filter != "All":
        visible = visible[visible["verification_status"] == status_filter]
    st.caption(f"Showing {len(visible)} of {len(registry)} candidate domains. Only CDX-verified domains are eligible for analysis.")
    cols = ["dataset_type", "website_name", "domain", "industry", "founding_date_documented",
            "expected_first_capture", "first_archived_capture", "First capture in export",
            "Latest capture in export", "research_priority", "inclusion_reason",
            "verification_status", "cdx_query_status", "Capture rows", "source_url"]
    visible["source_url"] = visible["source_url"].fillna("")
    st.dataframe(visible[cols], column_config={"source_url": st.column_config.LinkColumn("Wayback calendar")},
                 hide_index=True, use_container_width=True)
    st.caption("Founding dates and expected windows were transcribed from Kima’s supplied blueprint; they are not capture dates. w3.org and microsoft.com verification is attributed to that report. The saved export now includes bounded CDX probes for montsame.mn and num.edu.mn; most registry domains still need a full query.")
else:
    theme.empty_state("Registry is empty", "Add candidate websites to data/websites_seed.csv, with a source URL for each inclusion.")

st.markdown("## Sources and collection dates")
sources = source_manifest.get("sources", {})
source_rows = [
    {"Source": "Internet Archive Wayback CDX", "Purpose": "Historical capture timestamps and URLs", "Records": summary["capture_records"], "Collection date": wayback_collected_label},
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
    "1. Maintain a curated registry with dataset, domain, expected archive window, inclusion reason, and verification status.\n"
    "2. Query Wayback CDX for HTTP 200 HTML captures; expected windows remain candidates until CDX returns records.\n"
    "3. The registry collector collapses the index to one capture per year, then selects up to three representative years in each dataset-specific period.\n"
    "4. Save capture metadata locally. Archived HTML and page features are a separate stage and are not downloaded by the registry collector.\n"
    "5. Keep live-site observations separate from historical captures. The interface reads processed files and does not scrape when opened."
)
st.caption(f"The export contains the existing 1212.mn and data.mn records plus a bounded five-capture Montsame CDX probe, collected {wayback_collected_label}. No archived HTML was downloaded.")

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
    st.write("Saved capture metadata currently covers `1212.mn`, `data.mn`, and a bounded five-record `montsame.mn` CDX probe. It does not yet support representative global-versus-Mongolia technology comparisons.")
with limit2:
    st.markdown("### Known gaps")
    st.write(f"Global capture rows: {summary['capture_records_global']}. Archived HTML downloads: {summary['html_downloads']}. Extracted page features: {summary['page_feature_records']}. Screenshot records: {export.get('screenshots', 0)}.")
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
data/web_through_time/wayback_export_manifest.json
data/web_through_time/wayback_registry_cdx_results.csv""", language="text")
    st.write("See `collector/collect_registry_metadata.py` for the metadata-only CDX pass, `collector/web_through_time.py` for the archive collector, and `supabase/migrations/0004_web_through_time.sql` for the normalized research schema.")

