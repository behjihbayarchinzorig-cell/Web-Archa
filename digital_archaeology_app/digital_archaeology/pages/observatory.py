"""Home page for the Web Through Time research observatory."""
import plotly.express as px
import streamlit as st

import theme
from data_access.research_dataset import capture_counts, dataset_summary, load_research_bundle

theme.apply("observatory")
bundle = load_research_bundle()
summary = dataset_summary(bundle)

theme.header(
    "GLOBAL WEB EVOLUTION · MONGOLIA'S DIGITAL HISTORY",
    "How the web grew up — and how Mongolia joined it.",
    "A research observatory comparing international web history with Mongolia’s distinct digital timeline, grounded in archived records and explicit about gaps in the evidence.",
)

st.markdown(
    '<div class="da-observatory-start"><div class="kicker">A DIGITAL HISTORY, BUILT FROM EVIDENCE</div>'
    '<div class="title">Explore what changed, when it changed, and where the record is incomplete.</div>'
    '<div class="copy">Wayback captures and documented historical sources support the research. The current export contains Mongolian metadata only; '
    'verified global captures and page-level measurements are still being assembled.</div></div>',
    unsafe_allow_html=True,
)

global_col, mongolia_col = st.columns(2, gap="large")
with global_col:
    st.markdown("### 01 · Global Web Evolution")
    st.write("Follow design, technology, structure, and functionality across five global research periods.")
    st.metric("Candidate websites", f"{summary['candidate_global']:,}")
    st.caption(f"Capture records available: {summary['capture_records_global']:,}. No global capture records are in the current export.")
    st.page_link("pages/global_web.py", label="Explore Global Web →")
with mongolia_col:
    st.markdown("### 02 · Mongolia’s Digital Evolution")
    st.write("Follow Mongolia’s M1–M5 chronology, shaped by connectivity, institutions, mobile adoption, and digital government.")
    st.metric("Websites with capture records", f"{summary['websites_with_capture_metadata']:,}")
    st.caption(f"{summary['capture_records_mongolia']:,} capture metadata rows; {summary['representative_records']:,} representative records.")
    st.page_link("pages/mongolia.py", label="Explore Mongolia →")

st.markdown("## Research coverage so far")
metrics = st.columns(4)
metrics[0].metric("Candidate sites", f"{summary['candidate_sites']:,}")
metrics[1].metric("Archive metadata rows", f"{summary['capture_records']:,}")
metrics[2].metric("HTML pages downloaded", f"{summary['html_downloads']:,}")
metrics[3].metric("Page feature records", f"{summary['page_feature_records']:,}")
st.caption("Capture counts describe records in this export, not the number of active websites or web activity. Missing records remain unknown.")

counts = capture_counts(bundle)
if not counts.empty:
    fig = px.bar(counts, x="research_period", y="records", color="dataset_type", barmode="group",
                 category_orders={"research_period": [
                     "1990-1999 Early Web", "2000-2009 Web 2.0", "2010-2015 Mobile and social web",
                     "2016-2020 Modern web platforms", "2021-2026 Contemporary web"]},
                 title="Wayback metadata coverage by research period")
    fig.update_layout(xaxis_title="Research period", yaxis_title="Capture metadata records", legend_title="Dataset")
    theme.show_chart(fig, "These bars describe the exported archive records. A missing bar is missing collection evidence, not zero web activity.", 390)

st.markdown("## Follow the research")
left, right = st.columns(2, gap="large")
with left:
    st.markdown("### Compare the two histories")
    st.write("Compare capture coverage now; compare technologies and design once the required page features exist.")
    st.page_link("pages/compare.py", label="Open Comparison →")
with right:
    st.markdown("### See how the dataset was built")
    st.write("Review source dates, selection rules, feature definitions, and the records still missing.")
    st.page_link("pages/research.py", label="Open Research & Data →")

st.markdown("## Findings status")
theme.empty_state(
    "No cross-dataset findings published yet",
    "The current archive export contains Mongolian capture metadata only and no extracted HTML features. The platform will show adoption or design trends only when comparable measurements exist.",
)

