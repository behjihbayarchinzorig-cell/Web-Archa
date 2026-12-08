"""Web Through Time: research chapters first, collection evidence tools second."""
import streamlit as st

st.set_page_config(page_title="Web Through Time", page_icon=":material/history_edu:",
                   layout="wide", initial_sidebar_state="expanded")

pages = {
    "WEB THROUGH TIME": [
        st.Page("pages/observatory.py", title="Home", icon=":material/home:", default=True),
        st.Page("pages/global_web.py", title="Global Web", icon=":material/public:"),
        st.Page("pages/mongolia.py", title="Mongolia", icon=":material/location_on:"),
        st.Page("pages/compare.py", title="Comparison", icon=":material/compare_arrows:"),
        st.Page("pages/research.py", title="Research & Data", icon=":material/query_stats:"),
    ],
    "EVIDENCE TOOLS": [
        st.Page("pages/archive.py", title="Capture Search", icon=":material/manage_search:"),
        st.Page("pages/timeline.py", title="Capture Timeline", icon=":material/timeline:"),
        st.Page("pages/explorer.py", title="Website Directory", icon=":material/travel_explore:"),
        st.Page("pages/archive_compare.py", title="Capture Comparison", icon=":material/difference:"),
        st.Page("pages/research_lab.py", title="Analysis Workbench", icon=":material/science:"),
    ],
}
try:
    navigation = st.navigation(pages, position="sidebar")
except TypeError:            # older Streamlit without sidebar navigation
    navigation = st.navigation([page for section in pages.values() for page in section])
navigation.run()
