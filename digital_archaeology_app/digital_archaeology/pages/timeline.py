"""TIMELINE: when the archive holds captures, where evidence is dense and where it is thin."""
import pandas as pd
import plotly.express as px
import streamlit as st

import services
import theme
from core import archive_stats
from core.domain_utils import normalize_domain

theme.apply("archive")
theme.header("Timeline", "Archival evidence through time",
             "Capture frequency by year or month for the domain you loaded. Select a date range to inspect "
             "individual captures. Thin periods show where evidence is limited, not where a site was absent.")
services.show_preview_banner_if_needed()

loaded = services.loaded_captures()
if not loaded or not loaded["captures"]:
    theme.empty_state("No captures loaded", "Load a domain here, or in the Historical Archive for more options.")
    typed = st.text_input("Domain", value=st.session_state.get("archive_domain", ""), placeholder="example.mn")
    if st.button("Retrieve monthly captures"):
        domain = normalize_domain(typed)
        if not domain:
            st.warning("Please enter a domain such as example.mn.")
        else:
            with st.spinner("Asking the Internet Archive..."):
                caps, error = services.retrieve_captures(domain, collapse="timestamp:6", html_only=True)
            if error:
                st.error(error)
            elif not caps:
                theme.empty_state(f"No captures found for {domain}", "The index returned nothing for this domain.")
            else:
                services.store_captures(domain, caps, {"detail": "One per month", "limit": 5000})
                st.session_state["archive_domain"] = domain
                st.rerun()
    st.stop()

captures, domain = loaded["captures"], loaded["domain"]
frame = pd.DataFrame({"when": [c.captured_at for c in captures], "capture": captures})
st.markdown(f"## {domain}")
st.caption(f"{len(captures):,} captures loaded ({loaded['settings']['detail'].lower()}). Counts reflect that detail level.")

unit = st.radio("Group by", ["Year", "Month"], horizontal=True)
freq = "YS" if unit == "Year" else "MS"
counts = frame.set_index("when").resample(freq).size()          # resample keeps empty periods as 0
chart = counts.reset_index()
chart.columns = ["Period", "Captures"]
fig = px.bar(chart, x="Period", y="Captures", title=f"Captures per {unit.lower()}")
fig.update_xaxes(rangeslider_visible=True)
theme.show_chart(fig, "Drag the strip under the chart to zoom. Empty periods are periods without captures.", 400)

# ---- dense and thin periods ----------------------------------------------------------------------------
per_year = archive_stats.captures_per_year(captures)
nonzero = pd.Series([n for n in per_year.values() if n > 0])
st.markdown("## Dense and thin periods")
if len(nonzero) < 3:
    st.write("Fewer than three years have captures, so periods cannot be compared meaningfully yet.")
else:
    median = float(nonzero.median())
    dense = [y for y, n in per_year.items() if n >= 1.5 * median]
    thin = [y for y, n in per_year.items() if n <= 0.25 * median]
    st.write(f"Median captures in a year with any evidence: **{median:.0f}**.")
    st.markdown(f"- **High archival activity** (at least 1.5 times the median): {', '.join(map(str, dense)) or 'none'}")
    st.markdown(f"- **Limited archival evidence** (at most a quarter of the median, including years with none): "
                f"{', '.join(map(str, thin)) or 'none'}")
    st.caption("These thresholds are simple rules for orientation. They describe the archive's coverage, "
               "not how active the website itself was.")

st.markdown("## Newly discovered records")
st.write("Records found by the archive sync worker are stored in the database and appear in the Observatory "
         "feed as ARCHIVE DISCOVERY. The captures above were retrieved live in this session and are not stored yet.")

# ---- inspect a range ------------------------------------------------------------------------------------------
st.markdown("## Inspect a date range")
first, last = frame["when"].min().date(), frame["when"].max().date()
if first < last:
    start, end = st.slider("Date range", min_value=first, max_value=last, value=(first, last))
else:
    start, end = first, last
inside = frame[(frame["when"].dt.date >= start) & (frame["when"].dt.date <= end)]
st.write(f"{len(inside):,} captures between {start} and {end}.")
if inside.empty:
    theme.empty_state("No captures in this range", "The archive holds nothing for these dates.")
    st.stop()
table = pd.DataFrame({"Captured": [c.captured_at.strftime("%Y-%m-%d %H:%M") for c in inside["capture"]],
                      "Original URL": [c.original_url for c in inside["capture"]],
                      "HTTP status": [c.http_status or "" for c in inside["capture"]],
                      "Archived page": [c.archived_url for c in inside["capture"]]})
st.markdown(theme.html_table(table, link_columns=("Archived page",), max_rows=100), unsafe_allow_html=True)

st.markdown("### Compare two archived captures")
options = {f"{c.captured_at:%Y-%m-%d %H:%M}  {c.original_url}": c for c in inside["capture"].head(500)}
a_col, b_col = st.columns(2)
a_label = a_col.selectbox("Capture A (older)", list(options))
b_label = b_col.selectbox("Capture B (newer)", list(options), index=len(options) - 1)
if st.button("Open Capture Comparison"):
    a, b = options[a_label], options[b_label]
    if a.original_url != b.original_url:
        st.warning("Choose two captures of the same page address to compare them.")
    else:
        st.session_state["compare_pick"] = (a.original_url, a.archive_timestamp, b.archive_timestamp)
        st.switch_page("pages/archive_compare.py")
