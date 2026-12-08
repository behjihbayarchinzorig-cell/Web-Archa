"""Editorial, data-led opening story for Web Through Time."""
import plotly.express as px
import streamlit as st

import theme
from data_access.research_dataset import GLOBAL_PERIODS, MONGOLIA_PERIODS, dataset_summary, load_research_bundle

theme.apply("observatory")
bundle = load_research_bundle()
summary = dataset_summary(bundle)
captures = bundle.captures.copy()
mongolia = captures[captures["dataset_type"] == "mongolia"].copy() if not captures.empty else captures

theme.header(
    "WEB THROUGH TIME · AN EVIDENCE-LED STORY",
    "A website has two histories.",
    "When it appeared on the web—and when the archive managed to remember it. This project follows both, and keeps the gaps visible.",
)

st.markdown(
    '<div class="da-story-lede">The Wayback Machine is not a complete recording of the internet. Its traces tell us what was captured, when, and for which sites. '
    'They do not tell us how many people visited, or whether a missing page was offline.</div>',
    unsafe_allow_html=True,
)

st.markdown("## First, the collection we actually have")
stats = st.columns(4)
stats[0].metric("Sites with Wayback records", f"{summary['websites_with_capture_metadata']:,}")
stats[1].metric("Index records", f"{summary['capture_records']:,}")
stats[2].metric("Global capture rows", f"{summary['capture_records_global']:,}")
stats[3].metric("Page features extracted", f"{summary['page_feature_records']:,}")
st.caption("These are saved collection counts. A candidate domain is not counted as an archived record until a capture appears in the export.")

st.markdown("## A trace is not the whole weather")
st.markdown(
    '<div class="da-story-prose">These dots mark years when at least one capture appears in our saved export. A blank is a gap in this file, not proof a site disappeared. '
    'Collection depth also differs by domain: some rows come from an existing index export; Montsame and the National University of Mongolia have five-record CDX probes.</div>',
    unsafe_allow_html=True,
)

if not mongolia.empty:
    yearly = (mongolia.dropna(subset=["year"]).groupby(["year", "domain"]).size()
              .rename("Wayback index records").reset_index())
    yearly["year"] = yearly["year"].astype(int)
    domains = sorted(yearly["domain"].unique())
    chosen = st.multiselect("Sites in the exhibit", domains, default=domains, key="home_timeline_domains")
    shown = yearly[yearly["domain"].isin(chosen)]
    if shown.empty:
        theme.empty_state("Choose a site to see its saved timeline", "The chart uses capture rows in this local export.")
    else:
        fig = px.scatter(shown, x="year", y="domain", color="domain", size_max=10,
                         custom_data=["Wayback index records"], category_orders={"domain": domains},
                         title="Years represented in the saved Wayback export")
        fig.update_traces(marker={"size": 10}, hovertemplate="%{x}<br>%{y}<br>%{customdata[0]} saved index rows<extra></extra>")
        fig.update_xaxes(dtick=2, title="Year of capture")
        fig.update_yaxes(title="")
        theme.show_chart(fig, f"Each dot means at least one capture row is saved for that year. This export currently covers {len(domains)} Mongolian domains; it does not measure visits or site activity.", 420)

    if not yearly.empty:
        first_year = int(yearly["year"].min())
        last_year = int(yearly["year"].max())
        n_years = yearly["year"].nunique()
        st.markdown(
            f'<div class="da-story-claim"><span class="da-story-claim-label">WHAT THE SAVED RECORD SHOWS</span>'
            f'<strong>{first_year}–{last_year}</strong><span> is the year range represented in this export, across {len(domains)} Mongolian domains and {n_years} distinct capture years.</span></div>',
            unsafe_allow_html=True,
        )
else:
    theme.empty_state("The timeline is waiting for archived records", "No Wayback capture rows are currently loaded into this research export.")

st.markdown("## Two histories, kept separate")
left, right = st.columns([1, 1], gap="large")
with left:
    st.markdown("### When a site was founded")
    st.markdown('<div class="da-story-prose">A company, ministry, or university may predate its website by decades. An organization’s founding date is historical context—not evidence that a web page existed.</div>', unsafe_allow_html=True)
with right:
    st.markdown("### When the archive captured it")
    st.markdown('<div class="da-story-prose">A first capture date means the earliest record found in a specific archive export. It is not automatically the site’s launch date or its first-ever presence online.</div>', unsafe_allow_html=True)

st.markdown("## Mongolia needs its own timeline")
st.markdown(
    '<div class="da-story-prose">The Mongolian chapters use periods shaped by local connectivity and institutions. The global periods stay separate, so a global milestone does not get mistaken for a Mongolian one.</div>',
    unsafe_allow_html=True,
)
periods = ([{"Dataset": "Global", "Period": p} for p in GLOBAL_PERIODS]
           + [{"Dataset": "Mongolia", "Period": p} for p in MONGOLIA_PERIODS])
st.dataframe(periods, hide_index=True, use_container_width=True)

st.markdown("## Explore the evidence")
st.markdown('<div class="da-story-prose">Choose a chapter to inspect sites, capture records, and the collection gaps behind each comparison.</div>', unsafe_allow_html=True)
col1, col2, col3 = st.columns(3, gap="large")
with col1:
    st.markdown("### Global web")
    st.write("A candidate set is ready; no global Wayback rows are in this export yet.")
    st.page_link("pages/global_web.py", label="Enter the global chapter →")
with col2:
    st.markdown("### Mongolia")
    st.write("Inspect the archived `.mn` sites on Mongolia’s own timeline.")
    st.page_link("pages/mongolia.py", label="Enter the Mongolia chapter →")
with col3:
    st.markdown("### Research notes")
    st.write("Browse the candidate registry, methods, and missing evidence.")
    st.page_link("pages/research.py", label="Open data & methodology →")

st.markdown("## What this collection cannot show yet")
theme.empty_state(
    "No page-design findings are available yet",
    f"The export has {summary['html_downloads']:,} archived HTML downloads, {summary['page_feature_records']:,} extracted feature rows, and no verified global capture rows. We can describe saved archive coverage; we cannot yet tell a comparative story about design, technology adoption, or layout evolution.",
)

