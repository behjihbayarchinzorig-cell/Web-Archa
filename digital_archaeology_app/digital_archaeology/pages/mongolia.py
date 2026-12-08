"""Mongolia chapter: an editorial walk through its saved Wayback record."""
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
    captures["year"] = pd.to_numeric(captures["year"], errors="coerce")

theme.header(
    "CHAPTER 02 · MONGOLIA",
    "Mongolia’s web, as the archive remembers it.",
    "A guided look at the Mongolian Wayback records in this export. Each trace is a captured page—not a census of the country’s web.",
)
st.markdown(
    '<div class="da-story-lede">The sample is small, but the records let us ask a useful question: when did these sites become visible in the archive, and where does that record go quiet?</div>',
    unsafe_allow_html=True,
)

if captures.empty:
    theme.empty_state("No Mongolian archive records loaded", "This chapter will turn the saved capture index into an interactive story when records are available.")
else:
    domains = sorted(captures["domain"].dropna().unique())
    stats = st.columns(3)
    stats[0].metric("Domains in the export", f"{len(domains):,}")
    stats[1].metric("Wayback index rows", f"{len(captures):,}")
    stats[2].metric("Capture years represented", f"{captures['year'].nunique():,}")
    st.caption("These totals describe this export only. They do not measure the number of Mongolian websites or how often people used them.")

    site_summary = (captures.dropna(subset=["year"]).groupby("domain").agg(
        **{"First year in export": ("year", "min"), "Latest year in export": ("year", "max"), "Index rows": ("timestamp", "size")}
    ).reset_index().sort_values("First year in export"))

    st.markdown("## The first traces arrive at different times")
    if not site_summary.empty:
        earliest = site_summary.iloc[0]
        st.write(f"The earliest trace in the current export is {earliest['domain']} ({int(earliest['First year in export'])}). These are first dates in this export, not the websites’ launch dates.")
    st.dataframe(site_summary, hide_index=True, use_container_width=True)

    selected_domain = st.selectbox("Follow one site through the archive", domains, key="mongolia_story_domain")
    site_rows = captures[captures["domain"] == selected_domain].copy().dropna(subset=["year"])
    yearly = site_rows.groupby("year").size().rename("Wayback index rows").reset_index()
    yearly["year"] = yearly["year"].astype(int)
    fig = px.bar(yearly, x="year", y="Wayback index rows", title=f"The saved archive trace for {selected_domain}")
    fig.update_xaxes(dtick=1, title="Capture year")
    fig.update_yaxes(title="Index rows")
    limited_probe = site_rows["feature_status"].astype(str).str.contains("CDX probe limit=5", case=False).any()
    chart_note = (f"{selected_domain} is a bounded five-record CDX probe, so this plot shows only those returned records—not its full Wayback history."
                  if limited_probe else "Blank years mean no capture row in this export for that year. They do not prove that the site was offline or absent.")
    theme.show_chart(fig, chart_note, 390)

    st.markdown("## Read a capture, not just a count")
    st.markdown('<div class="da-story-prose">Pick an archived snapshot to inspect its timestamp and open the original Wayback record. Captures repeat across years and can differ in content; they are the raw material for the next research stage.</div>', unsafe_allow_html=True)
    choices = site_rows.sort_values("captured_at", ascending=False).copy()
    choices["capture_key"] = choices["timestamp"].astype(str)
    selected_key = st.selectbox(
        "Capture snapshot", choices["capture_key"].tolist(),
        format_func=lambda value: f"{value[:4]}-{value[4:6]}-{value[6:8]} {value[8:10]}:{value[10:12]}:{value[12:14]} UTC",
        key="mongolia_story_capture",
    )
    selected = choices[choices["capture_key"] == selected_key].iloc[0]
    selected_date = selected["captured_at"].strftime("%Y-%m-%d %H:%M:%S UTC")
    detail = st.columns([1, 2, 1])
    detail[0].metric("Captured", selected_date)
    detail[1].write("Original URL", selected["original_url"])
    detail[2].link_button("Open in Wayback ↗", selected["archive_url"], use_container_width=True)
    st.caption("The current collection contains capture metadata only. Archived HTML, screenshots, and extracted page features have not been added to this export.")

    st.markdown("## Put those years in Mongolia’s context")
    st.markdown('<div class="da-story-prose">These local periods follow the connectivity and public-service timeline from the research blueprint. They keep Mongolian developments readable on their own terms.</div>', unsafe_allow_html=True)
    st.dataframe([
        {"Period": MONGOLIA_PERIODS[0], "Historical frame": "Gateway era; access was still rare."},
        {"Period": MONGOLIA_PERIODS[1], "Historical frame": "Institutionalization, early portals, and national e-government planning."},
        {"Period": MONGOLIA_PERIODS[2], "Historical frame": "Broadband growth, news portals, social media, and e-banking."},
        {"Period": MONGOLIA_PERIODS[3], "Historical frame": "Mobile-first services, e-receipts, classifieds, and commerce."},
        {"Period": MONGOLIA_PERIODS[4], "Historical frame": "Digital government portals and fintech platforms."},
    ], hide_index=True, use_container_width=True)
    st.caption("Period context is a research framework; it does not imply a capture exists for every year or category.")

st.markdown("## The missingness matters")
features = int(bundle.export_manifest.get("page_feature_records", 0))
html_downloads = int(bundle.export_manifest.get("html_downloads", 0))
theme.empty_state(
    "This chapter can tell a capture story today",
    f"It cannot yet compare visual design or technology: {html_downloads} archived HTML pages and {features} extracted feature rows are available in the current export. The next exhibits need downloaded snapshots and screenshot evidence.",
)

if not seed.empty:
    with st.expander("All Mongolia research candidates"):
        st.dataframe(seed[["website_name", "domain", "industry", "source_url"]],
                     column_config={"source_url": st.column_config.LinkColumn("Site source")},
                     hide_index=True, use_container_width=True)

st.page_link("pages/research.py", label="How this sample was collected →")

