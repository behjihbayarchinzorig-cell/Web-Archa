"""Chapter 02: Mongolia's independent digital evolution."""
import pandas as pd
import plotly.express as px
import streamlit as st

import theme
from data_access.research_dataset import MONGOLIA_PERIODS, load_research_bundle

theme.apply("observatory")
bundle = load_research_bundle()
captures = bundle.captures[bundle.captures["dataset_type"] == "mongolia"].copy() if not bundle.captures.empty else bundle.captures.copy()
seed = bundle.seed[bundle.seed["dataset_type"] == "mongolia"].copy() if not bundle.seed.empty else bundle.seed.copy()
if not captures.empty:
    captures["captured_at"] = pd.to_datetime(captures["timestamp"], format="%Y%m%d%H%M%S", errors="coerce", utc=True)
    captures["year"] = captures["year"].fillna(captures["captured_at"].dt.year)

theme.header("CHAPTER 02 · MONGOLIA'S DIGITAL EVOLUTION", "Mongolia on its own timeline",
             "Trace Mongolian websites independently. Compare their timing and evidence with global developments only when the records support it.")

st.markdown("## Mongolia-specific historical periods")
st.write("These periods follow Mongolia’s connectivity and policy history; they are not forced into the global web eras.")
st.dataframe([
    {"Period": MONGOLIA_PERIODS[0], "Research context": "Gateway era; very low internet access; government, university, and ISP pioneers."},
    {"Period": MONGOLIA_PERIODS[1], "Research context": "Institutionalization, the ICT Agency, early news portals, and the E-Mongolia national programme."},
    {"Period": MONGOLIA_PERIODS[2], "Research context": "Broadband growth, private news portals, social media, and e-banking."},
    {"Period": MONGOLIA_PERIODS[3], "Research context": "4G and mobile-first services, e-receipts, classifieds, and commerce."},
    {"Period": MONGOLIA_PERIODS[4], "Research context": "The E-Mongolia single portal era, fintech applications, and digital government."},
], hide_index=True, use_container_width=True)
st.caption("The historical milestones guide periodization. A domain’s founding date and its first verified Wayback capture remain separate facts.")

websites = sorted(captures["domain"].dropna().unique()) if not captures.empty else []
selected_rows = int(captures["representative_selected"].sum()) if not captures.empty else 0
c1, c2, c3 = st.columns(3)
c1.metric("Mongolian candidate sites", f"{len(seed):,}")
c2.metric("Sites with archive metadata", f"{len(websites):,}")
c3.metric("Capture metadata rows", f"{len(captures):,}")
st.caption(f"The current export includes {selected_rows:,} representative rows. These counts describe archived records, not national web activity.")

if captures.empty:
    theme.empty_state("No Mongolian archive records loaded", "The chapter is ready for historical metadata and processed page features.")
else:
    st.markdown("## Coverage across the research periods")
    counts = (captures.groupby(["domain", "research_period"]).size().rename("records").reset_index())
    matrix = counts.pivot(index="domain", columns="research_period", values="records").reindex(columns=MONGOLIA_PERIODS).fillna(0).astype(int)
    matrix = matrix.reset_index().rename(columns={"domain": "Website"})
    st.dataframe(matrix, hide_index=True, use_container_width=True)
    st.caption("A zero means this export contains no record in that period. It does not establish that the site was absent or offline. Period bins use Mongolia’s M1–M5 chronology.")

    st.markdown("## What the archive records show")
    year_counts = captures.dropna(subset=["year"]).groupby(["year", "domain"]).size().rename("capture records").reset_index()
    year_counts["year"] = year_counts["year"].astype(int)
    fig = px.line(year_counts, x="year", y="capture records", color="domain", markers=True,
                  title="Wayback capture records by year")
    fig.update_layout(xaxis_title="Year of archived capture", yaxis_title="Records", legend_title="Website")
    theme.show_chart(fig, "This is the coverage in the saved CDX export. It is not a measure of page traffic, popularity, or national internet use.", 390)

    selected_domain = st.selectbox("Inspect a website", websites, key="mongolia_domain")
    site_rows = captures[captures["domain"] == selected_domain].sort_values("captured_at")
    first, last = site_rows["captured_at"].min(), site_rows["captured_at"].max()
    info1, info2, info3 = st.columns(3)
    info1.metric("Indexed capture records", f"{len(site_rows):,}")
    info2.metric("Earliest available in export", first.strftime("%Y-%m-%d") if pd.notna(first) else "Unknown")
    info3.metric("Latest available in export", last.strftime("%Y-%m-%d") if pd.notna(last) else "Unknown")
    shown = site_rows.sort_values("captured_at", ascending=False).head(15)
    view = shown[["timestamp", "original_url", "archive_url", "research_period", "representative_selected"]].copy()
    view["timestamp"] = shown["captured_at"].dt.strftime("%Y-%m-%d")
    view.columns = ["Capture date", "Original URL", "Wayback record", "Research period", "Representative sample"]
    st.dataframe(view, column_config={"Wayback record": st.column_config.LinkColumn("Wayback record")},
                 hide_index=True, use_container_width=True)

    st.markdown("## Page analysis status")
    features = int(bundle.export_manifest.get("page_feature_records", 0))
    html_downloads = int(bundle.export_manifest.get("html_downloads", 0))
    if not html_downloads or not features:
        theme.empty_state("Capture metadata is available; page measurements are not", f"HTML pages downloaded: {html_downloads}. Extracted page feature records: {features}. Design and technology comparisons remain unavailable.")

if not seed.empty:
    with st.expander("Mongolian research candidates"):
        st.dataframe(seed[["website_name", "domain", "industry", "source_url"]],
                     column_config={"source_url": st.column_config.LinkColumn("Site source")},
                     hide_index=True, use_container_width=True)

left, right = st.columns(2)
with left:
    st.page_link("pages/archive.py", label="Open archive evidence search →")
with right:
    st.page_link("pages/timeline.py", label="Open capture timeline tool →")

