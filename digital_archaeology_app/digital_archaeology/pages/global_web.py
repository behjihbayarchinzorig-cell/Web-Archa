"""Chapter 01: Global Web Evolution."""
import streamlit as st

import theme
from data_access.research_dataset import PERIODS, load_research_bundle

theme.apply("observatory")
bundle = load_research_bundle()
global_seed = bundle.seed[bundle.seed["dataset_type"] == "global"] if not bundle.seed.empty else bundle.seed
global_captures = bundle.captures[bundle.captures["dataset_type"] == "global"] if not bundle.captures.empty else bundle.captures

theme.header("CHAPTER 01 · GLOBAL WEB EVOLUTION", "The web, across five eras",
             "Investigate changes in design, code, structure, and interaction through a documented sample of international websites.")

period = st.selectbox("Research period", PERIODS, key="global_period")
selected_count = int((global_captures["research_period"] == period).sum()) if not global_captures.empty else 0
candidate_count = len(global_seed)

stat1, stat2, stat3 = st.columns(3)
stat1.metric("Candidate websites", f"{candidate_count:,}")
stat2.metric("Capture records in export", f"{len(global_captures):,}")
stat3.metric("Records in selected period", f"{selected_count:,}")
st.caption("Candidates are not evidence of archived pages. Current global capture coverage is empty.")

st.markdown("## What to investigate in this period")
st.write("Period labels organize the inquiry; they do not assert that a technology appeared everywhere at the same time.")
period_notes = {
    PERIODS[0]: "Early website structure, linked documents, basic typography and the first forms of navigation.",
    PERIODS[1]: "Social participation, search and commerce interfaces, richer scripting, and changing page structure.",
    PERIODS[2]: "Mobile access, social platforms, viewport handling, and responsive design evidence.",
    PERIODS[3]: "Large web platforms, component interfaces, and widespread mobile-first implementation patterns.",
    PERIODS[4]: "Contemporary application patterns, embedded media, modern layout systems, and current accessibility signals.",
}
st.markdown(f"**Research lens**  \n{period_notes[period]}")

st.markdown("## Measures planned for the chapter")
measures = [
    ("Structure", "Headings, paragraphs, links, forms, tables, navigation, semantic elements", "Not measured yet"),
    ("Design", "CSS layout, color, typography, media queries, responsive indicators", "Not measured yet"),
    ("Technology", "Scripts, stylesheets, libraries, framework evidence and confidence", "Not measured yet"),
    ("Interaction", "Forms, embedded media, scripts and page-level structure", "Not measured yet"),
]
st.dataframe(measures, column_config={0: "Research dimension", 1: "Observable features", 2: "Dataset status"},
             hide_index=True, use_container_width=True)

st.markdown("## Global candidate set")
if global_seed.empty:
    theme.empty_state("No global candidates listed", "Add representative international sites to data/websites_seed.csv with an inclusion source.")
else:
    st.dataframe(global_seed[["website_name", "domain", "country", "industry", "source_url"]],
                 column_config={"source_url": st.column_config.LinkColumn("Inclusion source")},
                 hide_index=True, use_container_width=True)

theme.empty_state(
    "Global analysis is waiting on collected evidence",
    "No global Wayback capture rows or HTML features are available in the current research export. This chapter will not display adoption charts until representative captures have been processed.",
)
st.page_link("pages/research.py", label="Review collection coverage and limitations →")
