"""OBSERVATORY: live activity, monitored domains, collection status, archive statistics."""
import html

import pandas as pd
import plotly.express as px
import streamlit as st

import services
import theme
from data_access.queries import EVENT_TYPES

theme.apply("observatory")
theme.header("Observatory", "Mongolian digital heritage, as observed",
             "What our monitor has detected on live websites, what the archives hold, and how reliably "
             "we are collecting. Every figure here comes from database records.")
services.show_preview_banner_if_needed()

st.markdown('<section class="da-observatory-start"><div class="kicker">MONGOLIA · DIGITAL HERITAGE OBSERVATORY</div>'
            '<div class="title">Trace what the web remembers.</div>'
            '<div class="copy">Search dated records from the Wayback Machine and Common Crawl, then set them beside '
            'Mongolia’s public communications statistics. Archive captures are historical evidence; live website '
            'monitoring is a separate dataset.</div></section>', unsafe_allow_html=True)
nav_archive, nav_context, _ = st.columns([1, 1, 3])
nav_archive.page_link("pages/archive.py", label="Explore web archives", icon=":material/history:")
nav_context.page_link("pages/research.py", label="View Mongolia context", icon=":material/monitoring:")

counts, run, events, domains = services.counts(), services.latest_run(), services.events(), services.domains()

# ---- source availability --------------------------------------------------------------------------
st.markdown("## Collection status")
if not counts.ok:
    theme.empty_state("Nothing to show yet" if counts.state == "not_configured" else "The database could not be read",
                      counts.message)
else:
    c = counts.data
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Monitored domains", f"{c['monitored_domains']}", help=f"{c['domains']} domains are listed in total.")
    m2.metric("Archive records retrieved", f"{c['archive_captures']:,}", help="Historical captures stored from web archives.")
    m3.metric("Snapshots collected", f"{c['snapshots']:,}", help="Observations made by our own monitoring.")
    m4.metric("Detected content changes", f"{c['changes']:,}")
    finished = (run.data or {}).get("finished_at") if run.ok else None
    when = pd.to_datetime(finished, utc=True).strftime("%Y-%m-%d %H:%M UTC") if finished else None
    st.markdown(f"**Latest successful collection:** {html.escape(when) if when else 'none recorded yet'}")

a, b = st.columns([2, 3])
with a:
    st.markdown("### Source availability")
    rows = [("Database", "connected, read-only" if counts.state == "live" else
             "sample data" if counts.state == "preview" else "not connected")]
    check = st.session_state.get("wb_check")
    rows.append(("Wayback CDX", check[1] if check else "not checked in this session"))
    rows.append(("Common Crawl", "queryable by crawl collection"))
    rows.append(("Mongolia context data", "1212.mn API + Data.mn CSV, loaded on demand in Research Lab"))
    rows.append(("Website monitor", "see latest collection above"))
    st.markdown("".join(f'<div class="da-feed-meta" style="padding:.25rem 0"><b style="color:{theme.palette()["text"]}">'
                        f'{html.escape(k)}</b>&nbsp; {html.escape(v)}</div>' for k, v in rows), unsafe_allow_html=True)
    if st.button("Check Wayback CDX now"):
        st.session_state["wb_check"] = services.check_wayback()
        st.rerun()
with b:
    st.markdown("### Event types")
    st.markdown("".join(f'<p style="margin:.25rem 0">{theme.badge(t)}</p>' for t in EVENT_TYPES) +
                '<p class="da-feed-meta">Monitoring events describe what our worker saw on live sites. '
                'ARCHIVE DISCOVERY entries are historical records added from web archives and are never '
                'mixed with live changes.</p>', unsafe_allow_html=True)

# ---- live activity feed ---------------------------------------------------------------------------
st.markdown("## Live activity")
if not events.ok:
    theme.empty_state("No activity to show", events.message)
    st.stop()
feed = events.data
if feed.empty:
    theme.empty_state("No events recorded yet",
                      "The database is connected but contains no monitoring events or archive records. "
                      "Events appear after the first scheduled collection runs.")
    st.stop()

f1, f2, f3, f4 = st.columns(4)
sel_domains = f1.multiselect("Domain", sorted(feed["domain"].unique()))
sel_categories = f2.multiselect("Category", sorted(feed["category"].dropna().unique()))
sel_types = f3.multiselect("Event type", EVENT_TYPES)
lo, hi = feed["occurred_at"].min().date(), feed["occurred_at"].max().date()
span = f4.date_input("Date range", (lo, hi), min_value=lo, max_value=hi) if lo < hi else (lo, hi)
if sel_domains:
    feed = feed[feed["domain"].isin(sel_domains)]
if sel_categories:
    feed = feed[feed["category"].isin(sel_categories)]
if sel_types:
    feed = feed[feed["event_type"].isin(sel_types)]
if isinstance(span, tuple) and len(span) == 2:
    day = feed["occurred_at"].dt.date
    feed = feed[(day >= span[0]) & (day <= span[1])]

st.caption(f"{len(feed)} events match. Showing the newest 100.")
if feed.empty:
    theme.empty_state("No events match these filters", "Widen the date range or remove a filter.")
else:
    rows = []
    for _, e in feed.head(100).iterrows():
        link = theme.safe_link(e["link"])
        anchor = (f' <a href="{html.escape(link)}" target="_blank" rel="noopener noreferrer">Open page or record</a>'
                  if link else "")
        rows.append(
            f'<div class="da-feed-row"><div class="da-feed-meta">{e["occurred_at"].strftime("%Y-%m-%d %H:%M UTC")}'
            f'<br>{html.escape(str(e["source"]))}</div><div>{theme.badge(e["event_type"])}'
            f'<span class="da-domain">{html.escape(str(e["domain"]))}</span><br>'
            f'{html.escape(str(e["description"]))}{anchor}</div></div>')
    st.markdown("".join(rows), unsafe_allow_html=True)

# ---- domain activity overview -----------------------------------------------------------------------
st.markdown("## Domain activity")
if not feed.empty:
    by_domain = feed.groupby(["domain", "event_type"]).size().reset_index(name="events")
    fig = px.bar(by_domain, x="events", y="domain", color="event_type", orientation="h",
                 color_discrete_map=theme.EVENT_COLORS, title="Events per domain in the selected range")
    fig.update_yaxes(title=None, categoryorder="total ascending")
    fig.update_xaxes(title=None)
    theme.show_chart(fig, "Each bar is a domain; its colours split the events by type.",
                     height=max(260, 46 * by_domain["domain"].nunique() + 90))
if domains.ok and not domains.data.empty:
    table = domains.data[["domain_name", "category", "language", "monitoring_enabled", "last_collected_at"]].copy()
    table["last_collected_at"] = table["last_collected_at"].dt.strftime("%Y-%m-%d %H:%M UTC")
    table["monitoring_enabled"] = table["monitoring_enabled"].map({True: "monitored", False: "not monitored"})
    table.columns = ["Domain", "Category", "Language", "Monitoring", "Last collected"]
    with st.expander(f"All {len(table)} listed domains"):
        st.markdown(theme.html_table(table), unsafe_allow_html=True)
