"""DOMAIN EXPLORER: search the monitored domains and open an investigation page for each."""

import pandas as pd
import plotly.express as px
import streamlit as st

import services
import theme
from core import archive_stats
from core.domain_utils import normalize_domain

theme.apply("observatory")
services.show_preview_banner_if_needed()
domains = services.domains()

CATEGORY_NAMES = {"government": "Government", "news_media": "News and media", "education": "Education",
                  "technology": "Technology", "culture_heritage": "Culture and heritage", "other": "Other"}


def investigation(row: pd.Series) -> None:
    """One domain's own page: details, monitoring history, historical record availability."""
    if st.button("Back to all domains"):
        st.query_params.clear()
        st.rerun()
    theme.header("Domain investigation", str(row["display_name"]), str(row["domain_name"]))

    info = pd.DataFrame({"Field": ["Domain", "Category", "Language", "Country", "Monitoring",
                                   "Collection interval", "Last collected", "Listed because"],
                         "Value": [row["domain_name"], CATEGORY_NAMES.get(row["category"], row["category"]),
                                   row["language"] or "not recorded", row["country"],
                                   "monitored" if row["monitoring_enabled"] else "not monitored",
                                   f"every {row['collection_interval_hours']} hours",
                                   row["last_collected_at"].strftime("%Y-%m-%d %H:%M UTC")
                                   if pd.notna(row["last_collected_at"]) else "never collected",
                                   row["source_url"]]})
    st.markdown(theme.html_table(info, link_columns=("Value",)), unsafe_allow_html=True)

    history = services.history(int(row["id"]))
    st.markdown("## Monitoring history")
    if not history.ok:
        theme.empty_state("History unavailable", history.message)
    else:
        snaps, changes = history.data["snapshots"], history.data["changes"]
        if snaps.empty:
            theme.empty_state("No snapshots yet", "Our monitor has not collected this domain, or monitoring is switched off.")
        else:
            ok = int((snaps["extraction_status"] == "ok").sum())
            m1, m2, m3 = st.columns(3)
            m1.metric("Recent snapshots", len(snaps))
            m2.metric("Successful", ok)
            m3.metric("Detected changes", len(changes))
            view = snaps[["collected_at", "page_url", "http_status", "extraction_status"]].copy()
            view["collected_at"] = view["collected_at"].dt.strftime("%Y-%m-%d %H:%M UTC")
            view.columns = ["Collected", "Page", "HTTP status", "Result"]
            st.markdown(theme.html_table(view.head(50)), unsafe_allow_html=True)
            st.caption("A result other than 'ok' records what our request met on that day. "
                       "It does not mean the website has disappeared.")

    st.markdown("## Historical record availability")
    archive = history.data["archive"] if history.ok else pd.DataFrame()
    if archive.empty:
        st.caption("No archive captures for this domain are stored in the database yet.")
    else:
        per_year = archive["archive_timestamp"].dt.year.value_counts().sort_index().reset_index()
        per_year.columns = ["Year", "Captures"]
        fig = px.bar(per_year, x="Year", y="Captures", title="Archive captures stored for this domain")
        theme.show_chart(fig, "Each bar counts stored archive captures in that year.", 300)
    st.markdown("### Check the Internet Archive now")
    if st.button("Retrieve captures from the Wayback Machine"):
        captures, error = services.retrieve_captures(str(row["domain_name"]), collapse="timestamp:6")
        if error:
            st.error(error)
        elif not captures:
            theme.empty_state("No captures found", "The Wayback index returned no captures for this domain.")
        else:
            summary = archive_stats.summarize(captures)
            services.store_captures(str(row["domain_name"]), captures, {"collapse": "timestamp:6"})
            st.write(f"{summary['total']} monthly captures from {summary['first']:%Y-%m-%d} to "
                     f"{summary['last']:%Y-%m-%d}, in {summary['years_with_captures']} different years.")
            st.page_link("pages/archive.py", label="Browse these captures in the Historical Archive")


if not domains.ok:
    theme.header("Domain Explorer", "Mongolian domains under investigation",
                 "Search the curated list of monitored domains and open an investigation page for each.")
    theme.empty_state("No domain list available", domains.message)
    st.markdown("### Investigate any domain in the archive")
    typed = st.text_input("Domain", placeholder="example.mn")
    if st.button("Open in Historical Archive"):
        clean = normalize_domain(typed)
        if clean:
            st.session_state["archive_domain"] = clean
            st.switch_page("pages/archive.py")
        else:
            st.warning("That does not look like a domain name.")
    st.stop()

df = domains.data
selected = st.query_params.get("domain")
if selected:
    match = df[df["domain_name"] == selected]
    if not match.empty:
        investigation(match.iloc[0])
        st.stop()
    st.warning(f"The domain '{selected}' is not in the list.")

theme.header("Domain Explorer", "Mongolian domains under investigation",
             "Search the curated list of monitored domains and open an investigation page for each.")
if df.empty:
    theme.empty_state("The domain list is empty", "Domains are added by the project owner from authoritative "
                      "directories (see data/domains_seed_TEMPLATE.csv).")
    st.stop()

c1, c2, c3, c4 = st.columns([2, 1, 1, 1])
query = c1.text_input("Search by domain or name", placeholder="part of a domain name")
cats = c2.multiselect("Category", sorted(df["category"].unique()), format_func=lambda c: CATEGORY_NAMES.get(c, c))
langs = c3.multiselect("Language", sorted(df["language"].dropna().unique()))
status = c4.selectbox("Monitoring", ["All", "Monitored", "Not monitored"])

found = df
if query:
    q = query.lower().strip()
    found = found[found["domain_name"].str.contains(q, regex=False) | found["display_name"].str.lower().str.contains(q, regex=False)]
if cats:
    found = found[found["category"].isin(cats)]
if langs:
    found = found[found["language"].isin(langs)]
if status != "All":
    found = found[found["monitoring_enabled"] == (status == "Monitored")]

st.markdown(f"## {len(found)} of {len(df)} domains")
if found.empty:
    theme.empty_state("No domain matches", "Remove a filter or shorten the search text.")
    st.stop()
view = found[["domain_name", "display_name", "category", "language", "monitoring_enabled"]].copy()
view["category"] = view["category"].map(lambda c: CATEGORY_NAMES.get(c, c))
view["monitoring_enabled"] = view["monitoring_enabled"].map({True: "monitored", False: "not monitored"})
view.columns = ["Domain", "Name", "Category", "Language", "Monitoring"]
st.markdown(theme.html_table(view), unsafe_allow_html=True)

st.markdown("### Open an investigation page")
pick1, pick2 = st.columns([3, 1])
choice = pick1.selectbox("Domain", list(found["domain_name"]), label_visibility="collapsed")
if pick2.button("Investigate"):
    st.query_params["domain"] = choice
    st.rerun()
