"""Research comparison between the global and Mongolian datasets."""
import plotly.express as px
import streamlit as st

import theme
from data_access.research_dataset import GLOBAL_PERIODS, MONGOLIA_PERIODS, coverage_matrix, dataset_summary, load_research_bundle

theme.apply("observatory")
bundle = load_research_bundle()
summary = dataset_summary(bundle)

theme.header("ANALYTICAL BRIDGE", "Compare global and Mongolia",
             "Separate archive coverage from technology adoption. This page reports the evidence available for comparison and what is still missing.")

coverage = coverage_matrix(bundle)
coverage["dataset_type"] = coverage["dataset_type"].map({"global": "Global", "mongolia": "Mongolia"})
fig = px.bar(coverage, x="research_period", y="capture records", color="dataset_type", barmode="group",
             category_orders={"research_period": GLOBAL_PERIODS + MONGOLIA_PERIODS}, title="Wayback records across separate research timelines")
fig.update_layout(xaxis_title="Research period", yaxis_title="Capture records", legend_title="Dataset")
theme.show_chart(fig, "Global periods and Mongolia’s M1–M5 periods use different historical boundaries. Counts describe records in this export; a zero is not evidence of zero web activity or technology adoption.", 400)

rows = [
    {"Dataset": "Global", "Candidate websites": summary["candidate_global"],
     "Sites with archive records": 0 if bundle.captures.empty else bundle.captures[bundle.captures["dataset_type"] == "global"]["domain"].nunique(),
     "Capture metadata rows": summary["capture_records_global"], "Page feature records": 0},
    {"Dataset": "Mongolia", "Candidate websites": summary["candidate_mongolia"],
     "Sites with archive records": bundle.captures[bundle.captures["dataset_type"] == "mongolia"]["domain"].nunique() if not bundle.captures.empty else 0,
     "Capture metadata rows": summary["capture_records_mongolia"], "Page feature records": summary["page_feature_records"]},
]
st.dataframe(rows, hide_index=True, use_container_width=True)

st.markdown("## What can be compared now")
if summary["capture_records_global"] == 0 or summary["page_feature_records"] == 0:
    theme.empty_state(
        "Technology and design comparisons are not supported yet",
        "The current export contains capture metadata for two Mongolian websites, no global capture rows, and no extracted page features. Adoption rates, responsive-design trends, and technology comparisons would be misleading until both datasets have comparable measurements.",
    )
else:
    st.info("Comparable page features are available. Select a research dimension to examine the two datasets.")

st.markdown("## Next comparison-ready measures")
st.dataframe([
    {"Measure": "Capture coverage", "Available": "Yes, with a major dataset imbalance", "Interpretation": "Archive records only"},
    {"Measure": "Page structure", "Available": "No extracted HTML features", "Interpretation": "Requires archived HTML"},
    {"Measure": "Responsive design", "Available": "No extracted CSS or viewport features", "Interpretation": "Requires CSS evidence"},
    {"Measure": "Technology adoption", "Available": "No evidence-coded technology features", "Interpretation": "Requires verified detections and confidence"},
], hide_index=True, use_container_width=True)

st.page_link("pages/research.py", label="Review data sources, methods, and gaps →")
st.page_link("pages/archive_compare.py", label="Compare two archived captures (text evidence tool) →")

