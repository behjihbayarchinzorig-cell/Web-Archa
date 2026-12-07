"""
DIGITAL ARCHAEOLOGY: Mongolian Digital Heritage Observatory.

Entry point: sets up the page, the navigation and the sidebar switch, then runs the selected page.
Run locally:   streamlit run app.py
"""
import streamlit as st

import services

st.set_page_config(page_title="Digital Archaeology", layout="wide", initial_sidebar_state="collapsed")

with st.sidebar:
    st.markdown("**Data mode**")
    st.toggle("UI preview with sample data", key="preview",
              help="Fills the empty pages with invented sample records so you can judge the layout. "
                   "Nothing shown in this mode is real.")
    _, state, message = services._reader_and_state()
    st.caption("Database: connected (read-only)" if state == "live" else
               "Database: not connected" if state == "not_configured" else f"Database: {message}")

pages = [
    st.Page("pages/observatory.py", title="Observatory", icon=":material/public:", default=True),
    st.Page("pages/explorer.py", title="Domain Explorer", icon=":material/travel_explore:"),
    st.Page("pages/archive.py", title="Historical Archive", icon=":material/history:"),
    st.Page("pages/timeline.py", title="Timeline", icon=":material/timeline:"),
    st.Page("pages/compare.py", title="Comparison Lab", icon=":material/difference:"),
    st.Page("pages/research.py", title="Research Lab", icon=":material/science:"),
]
try:
    navigation = st.navigation(pages, position="top")
except TypeError:            # older Streamlit without top navigation
    navigation = st.navigation(pages)
navigation.run()
