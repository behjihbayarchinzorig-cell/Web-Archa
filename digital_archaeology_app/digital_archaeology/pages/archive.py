"""HISTORICAL ARCHIVE: Internet Archive captures of a domain (live CDX queries)."""
import datetime as dt

import pandas as pd
import plotly.express as px
import streamlit as st

import services
import theme
from core import archive_stats
from core.domain_utils import normalize_domain

theme.apply("archive")
theme.header("Historical Archive", "What the Internet Archive holds",
             "Retrieve the captures the Wayback Machine has stored for a domain, filter them by year and "
             "open any archived page. Years with no captures are shown as gaps, never filled in.")
services.show_preview_banner_if_needed()

this_year = dt.date.today().year
with st.form("archive_query"):
    top1, top2 = st.columns([2, 1])
    typed = top1.text_input("Domain", value=st.session_state.get("archive_domain", ""), placeholder="example.mn")
    match_label = top2.selectbox("Match", list(services.MATCH_TYPES))
    y1, y2, y3, y4 = st.columns(4)
    years = y1.slider("Years", 1996, this_year, (1996, this_year))
    only_ok = y2.checkbox("Only successful captures (HTTP 200)")
    html_only = y3.checkbox("Only HTML pages", value=True)
    collapse_label = y4.selectbox("Detail", ["One per month", "One per day", "Every capture"])
    limit = st.select_slider("Maximum captures to retrieve", [500, 2000, 5000, 20000], value=5000)
    submitted = st.form_submit_button("Retrieve captures")

if submitted:
    domain = normalize_domain(typed)
    if not domain:
        st.warning("Please enter a domain such as example.mn (a page address also works).")
    else:
        collapse = {"One per month": "timestamp:6", "One per day": "timestamp:8", "Every capture": None}[collapse_label]
        with st.spinner("Asking the Internet Archive..."):
            captures, error = services.retrieve_captures(
                domain, match_type=services.MATCH_TYPES[match_label], year_from=years[0], year_to=years[1],
                only_ok=only_ok, html_only=html_only, collapse=collapse, limit=limit)
        st.session_state["archive_domain"] = domain
        if error:
            st.error(error)
        else:
            services.store_captures(domain, captures, {"detail": collapse_label, "limit": limit,
                                                       "years": years, "only_ok": only_ok, "html_only": html_only})

loaded = services.loaded_captures()
if not loaded:
    theme.empty_state("No captures loaded yet", "Enter a domain above and press Retrieve captures. "
                      "Results come straight from the Internet Archive's index.")
    st.stop()

captures, domain = loaded["captures"], loaded["domain"]
if not captures:
    theme.empty_state(f"No captures found for {domain}",
                      "The index returned nothing for these settings. That means the archive has no matching "
                      "record, not that the website never existed. Try wider years or untick the filters.")
    st.stop()

summary = archive_stats.summarize(captures)
st.markdown(f"## {domain}")
m1, m2, m3, m4 = st.columns(4)
m1.metric("Captures retrieved", f"{summary['total']:,}")
m2.metric("First capture", f"{summary['first']:%Y-%m-%d}")
m3.metric("Latest capture", f"{summary['last']:%Y-%m-%d}")
m4.metric("Years with captures", summary["years_with_captures"])
if len(captures) >= loaded["settings"]["limit"]:
    theme.note(f"The retrieval limit of {loaded['settings']['limit']:,} was reached, so later or earlier "
               "captures may be missing. Narrow the years or raise the limit.", warn=True)
st.caption(f"Detail level: {loaded['settings']['detail'].lower()}. Retrieved {loaded['retrieved_at']:%Y-%m-%d %H:%M UTC}. "
           "With 'one per month', counts show months with captures, not every capture.")

per_year = archive_stats.captures_per_year(captures)
st.markdown("## Capture frequency")
chart = pd.DataFrame({"Year": list(per_year), "Captures": list(per_year.values())})
fig = px.bar(chart, x="Year", y="Captures", title="Captures per year")
fig.update_xaxes(dtick=1)
theme.show_chart(fig, "Each bar counts captures in that year. A missing bar is a year without captures.", 320)

gaps = summary["gaps"]
st.markdown("## Missing historical periods")
if gaps:
    for g in gaps:
        span = f"{g.start_year}" if g.length == 1 else f"{g.start_year} to {g.end_year}"
        st.markdown(f"- **{span}**: no captures in the archive ({g.length} year{'s' if g.length > 1 else ''}). "
                    "This means the archive holds nothing for that period, not that the site was offline or did not exist.")
else:
    st.markdown("No full year without captures between the first and the latest capture.")

st.markdown("## Browse captures")
chosen_years = st.multiselect("Show only these years", [y for y, n in per_year.items() if n], default=[])
shown = [c for c in captures if not chosen_years or c.year in chosen_years]
frame = pd.DataFrame({
    "Captured": [c.captured_at.strftime("%Y-%m-%d %H:%M") for c in shown],
    "Original URL": [c.original_url for c in shown], "HTTP status": [c.http_status or "" for c in shown],
    "Type": [c.mime_type or "" for c in shown], "Archived page": [c.archived_url for c in shown]})
st.markdown(theme.html_table(frame, link_columns=("Archived page",)), unsafe_allow_html=True)

st.markdown("## Archived pages by address")
pages_seen = pd.Series([c.original_url for c in shown]).value_counts().head(15).reset_index()
pages_seen.columns = ["Original URL", "Captures"]
st.markdown(theme.html_table(pages_seen), unsafe_allow_html=True)
st.page_link("pages/timeline.py", label="Explore these captures on the Timeline")
st.page_link("pages/compare.py", label="Compare two captures in the Comparison Lab")
