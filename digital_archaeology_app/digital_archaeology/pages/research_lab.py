"""Legacy analysis workbench: activity trends, coverage, languages and text statistics."""
import pandas as pd
import plotly.express as px
import streamlit as st

import services
import theme
from core import archive_stats, text_analysis

theme.apply("observatory")
theme.header("EVIDENCE TOOL · ANALYSIS WORKBENCH", "Patterns across the collected data",
             "Analytical tools that work on stored records and on text you provide. With little data the "
             "charts stay simple on purpose: advanced models come once the collection is large enough to support them.")
services.show_preview_banner_if_needed()

CATEGORY_NAMES = {"government": "Government", "news_media": "News and media", "education": "Education",
                  "technology": "Technology", "culture_heritage": "Culture and heritage", "other": "Other"}


def table(name: str, columns: str) -> tuple[pd.DataFrame | None, str]:
    """(DataFrame or None, message). Warns when the row cap truncated the table."""
    result = services.table(name, columns)
    if not result.ok:
        return None, result.message
    frame, truncated = result.data
    return frame, ("Only the first 20,000 rows were loaded, so totals may be understated." if truncated else "")


def need_data(frame, message: str, what: str) -> bool:
    if frame is None:
        theme.empty_state(f"{what} unavailable", message)
        return False
    if frame.empty:
        theme.empty_state(f"No {what.lower()} yet", "The table is empty. It fills as the collection workers run.")
        return False
    return True


tabs = st.tabs(["Activity", "Domain growth", "Archive coverage", "Change frequency",
                "Languages and categories", "Mongolian text", "Mongolia context"])
domains = services.domains()
names = (dict(zip(domains.data["id"], domains.data["domain_name"])) if domains.ok and not domains.data.empty else {})

with tabs[0]:
    snaps, warn = table("snapshots", "domain_id,collected_at,language,extraction_status")
    if need_data(snaps, warn, "Snapshots"):
        snaps["collected_at"] = pd.to_datetime(snaps["collected_at"], utc=True)
        weekly = snaps.set_index("collected_at").groupby("extraction_status").resample("W").size().reset_index(name="snapshots")
        fig = px.bar(weekly, x="collected_at", y="snapshots", color="extraction_status", title="Snapshots collected per week")
        fig.update_xaxes(title=None)
        theme.show_chart(fig, "Each bar is a week of monitoring, split by what happened on each visit. "
                              "Non-'ok' results record failed requests, not disappearances.")
        if warn:
            st.caption(warn)

with tabs[1]:
    if domains.ok and not domains.data.empty:
        growth = domains.data.sort_values("created_at").assign(total=lambda d: range(1, len(d) + 1))
        fig = px.line(growth, x="created_at", y="total", markers=True, title="Domains added to the list over time")
        fig.update_xaxes(title=None)
        fig.update_yaxes(title="listed domains")
        theme.show_chart(fig, "This shows our own list growing. It says nothing about how many Mongolian websites exist.")
    else:
        theme.empty_state("No domains yet", domains.message or "The domain list is empty.")

with tabs[2]:
    archive, warn = table("archive_captures", "domain_id,archive_timestamp")
    if need_data(archive, warn, "Archive captures"):
        archive["archive_timestamp"] = pd.to_datetime(archive["archive_timestamp"], utc=True)
        archive["year"] = archive["archive_timestamp"].dt.year
        archive["domain"] = archive["domain_id"].map(names).fillna("unknown")
        grouped = archive.groupby(["year", "domain"]).size().reset_index(name="captures")
        fig = px.bar(grouped, x="year", y="captures", color="domain", title="Stored archive captures per year")
        theme.show_chart(fig, "Each bar stacks the captures of each domain in that year. Short bars mean thin "
                              "archival evidence, not a quiet year online.")
        years = {int(y): int(n) for y, n in archive["year"].value_counts().items()}
        per_year = {y: years.get(y, 0) for y in range(min(years), max(years) + 1)}
        gaps = archive_stats.find_gaps(per_year)
        st.write("Years without any stored capture: " + (", ".join(f"{g.start_year}-{g.end_year}" if g.length > 1
                                                                   else str(g.start_year) for g in gaps) or "none"))
    loaded = services.loaded_captures()
    if loaded and loaded["captures"]:
        per_year = archive_stats.captures_per_year(loaded["captures"])
        fig = px.bar(pd.DataFrame({"year": list(per_year), "captures": list(per_year.values())}), x="year", y="captures",
                     title=f"Captures retrieved live for {loaded['domain']}")
        theme.show_chart(fig, "Retrieved from the Internet Archive in this session; not stored in the database.", 300)

with tabs[3]:
    changes, warn = table("changes", "domain_id,detected_at,change_type")
    if need_data(changes, warn, "Changes"):
        changes["domain"] = changes["domain_id"].map(names).fillna("unknown")
        grouped = changes.groupby(["domain", "change_type"]).size().reset_index(name="events")
        fig = px.bar(grouped, x="events", y="domain", color="change_type", orientation="h", title="Detected changes per domain")
        fig.update_yaxes(title=None, categoryorder="total ascending")
        theme.show_chart(fig, "Each bar counts change events for a domain. Only meaningful text differences are recorded.")

with tabs[4]:
    if domains.ok and not domains.data.empty:
        left, right = st.columns(2)
        langs = domains.data["language"].fillna("not recorded").value_counts().reset_index()
        langs.columns = ["language", "domains"]
        with left:
            fig = px.bar(langs, x="domains", y="language", orientation="h", title="Domains by language")
            fig.update_yaxes(title=None, categoryorder="total ascending")
            theme.show_chart(fig, "Language as recorded when the domain was listed.", 300)
        cats = domains.data["category"].map(lambda c: CATEGORY_NAMES.get(c, c)).value_counts().reset_index()
        cats.columns = ["category", "domains"]
        with right:
            fig = px.bar(cats, x="domains", y="category", orientation="h", title="Domains by category")
            fig.update_yaxes(title=None, categoryorder="total ascending")
            theme.show_chart(fig, "How the listed domains split across categories.", 300)
    else:
        theme.empty_state("No domains yet", domains.message or "The domain list is empty.")
    snaps, warn = table("snapshots", "language,extraction_status")
    if snaps is not None and not snaps.empty:
        detected = snaps[snaps["extraction_status"] == "ok"]["language"].fillna("undetermined").value_counts().reset_index()
        detected.columns = ["language", "snapshots"]
        fig = px.bar(detected, x="snapshots", y="language", orientation="h", title="Detected language of collected pages")
        fig.update_yaxes(title=None, categoryorder="total ascending")
        theme.show_chart(fig, "From a simple letter-based detector. 'undetermined' means the text was inconclusive.", 300)

with tabs[5]:
    st.write("Paste Mongolian (Cyrillic) or any other text to see simple statistics. "
             "Nothing is stored.")
    last = st.session_state.get("last_compare_text")
    default = last if st.checkbox("Use the newer page text from the last comparison", disabled=not last) and last else ""
    text = st.text_area("Text", value=default, height=180, placeholder="Paste text here")
    if text.strip():
        r = text_analysis.analyze_text(text)
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Words", f"{r['words']:,}")
        c2.metric("Unique words", f"{r['unique_words']:,}")
        c3.metric("Sentences", f"{r['sentences']:,}")
        c4.metric("Average word length", f"{r['average_word_length']}")
        st.write(f"Cyrillic letters: **{r['cyrillic_share']:.0%}**. Language guess: **{r['language_guess'] or 'undetermined'}**. "
                 "Mongolian text is recognised by the letters Ү/ү and Ө/ө, which Russian lacks.")
        letters = pd.DataFrame({"Letter": list(r["mongolian_letter_counts"]), "Count": list(r["mongolian_letter_counts"].values())})
        left, right = st.columns(2)
        with left:
            top = pd.DataFrame(r["top_words"], columns=["Word", "Count"])
            fig = px.bar(top, x="Count", y="Word", orientation="h", title="Most frequent words")
            fig.update_yaxes(autorange="reversed", title=None)
            theme.show_chart(fig, "Raw frequency; no stop-word list is applied, so common function words appear.", 420)
        with right:
            st.markdown(theme.html_table(letters), unsafe_allow_html=True)
    with st.expander("Planned: NLP, clustering and anomaly detection"):
        st.write("These need a larger, reliable collection first. The text statistics above are the baseline "
                 "they will be measured against.")

with tabs[6]:
    st.markdown('<div class="da-eyebrow">MONGOLIA · CONTEXT RECORDS</div>', unsafe_allow_html=True)
    st.markdown("## Communications beyond the web archive")
    st.write("These public series add national context to the digital record. They describe internet use and older "
             "communications infrastructure; they do not measure individual website activity.")

    nso_col, datamn_col = st.columns(2, gap="large")
    with nso_col:
        st.markdown('<div class="da-source-card"><div class="da-source-kicker">OFFICIAL STATISTICS · LIVE API</div>'
                    '<div class="da-source-title">Internet use in Mongolia</div>'
                    '<div class="da-source-desc">Internet users per 1,000 population · annual series</div></div>',
                    unsafe_allow_html=True)
        if st.button("Load NSO series", key="load_nso_series", type="primary", use_container_width=True):
            with st.spinner("Requesting the NSO table (cached for 24 hours)…"):
                try:
                    services.nso_internet_users()
                    st.session_state["nso_series_loaded"] = True
                    st.session_state.pop("nso_series_error", None)
                except Exception as error:
                    st.session_state["nso_series_error"] = str(error)
        if st.session_state.get("nso_series_error"):
            st.error(st.session_state["nso_series_error"])
        if st.session_state.get("nso_series_loaded"):
            try:
                series = services.nso_internet_users()
                frame = series.frame.copy()
                time_col = next((c for c in frame.columns[:-1]
                                 if any(word in str(c).lower() for word in ("time", "year", "он", "жил"))), None)
                if time_col is None:
                    time_col = next((c for c in frame.columns[:-1]
                                     if frame[c].astype(str).str.fullmatch(r"\d{4}").sum() >= max(2, len(frame) // 2)), None)
                if time_col is None:
                    theme.empty_state("Series loaded, period not identified", "Open the source table to inspect its dimensions.")
                    st.dataframe(frame, use_container_width=True, hide_index=True)
                else:
                    frame["Value"] = pd.to_numeric(frame["Value"], errors="coerce")
                    selectors = [c for c in frame.columns[:-1] if c != time_col and frame[c].nunique(dropna=True) > 1]
                    if selectors:
                        sel_col = selectors[0]
                        labels = sorted(frame[sel_col].dropna().astype(str).unique())
                        default = next((label for label in labels if label.lower() in ("all", "national average", "улсын дүн")), labels[0])
                        chosen = st.selectbox(f"{sel_col}", labels, index=labels.index(default), key="nso_series_group")
                        frame = frame[frame[sel_col].astype(str) == chosen]
                    frame["Period"] = pd.to_numeric(frame[time_col].astype(str).str.extract(r"(\d{4})")[0], errors="coerce")
                    frame = frame.dropna(subset=["Period", "Value"]).sort_values("Period")
                    if frame.empty:
                        theme.empty_state("No numeric observations", "The selected NSO series returned no usable values.")
                    else:
                        latest = frame.iloc[-1]
                        st.metric("Latest reported period", f"{int(latest['Period'])}", f"{latest['Value']:,.1f} users per 1,000")
                        fig = px.line(frame, x="Period", y="Value", markers=True,
                                      title="Internet users per 1,000 population")
                        fig.update_yaxes(title="Users per 1,000")
                        theme.show_chart(fig, "Annual NSO indicator. It gives national context and is not a count of websites.", 320)
                        st.dataframe(frame.drop(columns="Period"), use_container_width=True, hide_index=True)
                st.caption(f"Source: National Statistics Office of Mongolia · 1212.mn · {series.title}. "
                           "Loaded live from the public API and cached in this session for 24 hours.")
                st.link_button("Open original NSO table", series.source_url)
            except Exception as error:
                st.error(f"Could not display the NSO series: {error}")
        else:
            st.caption("Source: National Statistics Office of Mongolia. The NSO API allows one request per second per IP; "
                       "this view makes a small, cached request only when you choose to load it.")

    with datamn_col:
        st.markdown('<div class="da-source-card"><div class="da-source-kicker">HISTORICAL DATASET · CSV</div>'
                    '<div class="da-source-title">Mongolia’s communications infrastructure</div>'
                    '<div class="da-source-desc">1940–1992 · 12 indicators · telephone, radio, post and television</div></div>',
                    unsafe_allow_html=True)
        if st.button("Load Data.mn dataset", key="load_datamn_series", use_container_width=True):
            with st.spinner("Loading the published Data.mn CSV…"):
                try:
                    services.data_mn_telecom()
                    st.session_state["datamn_series_loaded"] = True
                    st.session_state.pop("datamn_series_error", None)
                except Exception as error:
                    st.session_state["datamn_series_error"] = str(error)
        if st.session_state.get("datamn_series_error"):
            st.error(st.session_state["datamn_series_error"])
        if st.session_state.get("datamn_series_loaded"):
            try:
                frame = services.data_mn_telecom().copy()
                time_col = next((c for c in frame.columns
                                 if any(word in str(c).lower() for word in ("year", "time", "period", "он", "жил"))), None)
                if time_col is None:
                    time_col = next((c for c in frame.columns
                                     if frame[c].astype(str).str.fullmatch(r"\d{4}").sum() >= max(2, len(frame) // 2)), None)
                numeric_cols = []
                for column in frame.columns:
                    if column == time_col:
                        continue
                    converted = pd.to_numeric(frame[column].astype(str).str.replace(",", "", regex=False), errors="coerce")
                    if converted.notna().sum() >= 2:
                        frame[column] = converted
                        numeric_cols.append(column)
                category_cols = [c for c in frame.columns if c != time_col and c not in numeric_cols
                                 and 1 < frame[c].nunique(dropna=True) <= 20]
                chosen_value = None
                if category_cols:
                    category_col = category_cols[0]
                    category_values = sorted(frame[category_col].dropna().astype(str).unique())
                    chosen_value = st.selectbox("Indicator", category_values, key="datamn_indicator")
                    frame = frame[frame[category_col].astype(str) == chosen_value]
                if time_col and numeric_cols:
                    value_col = st.selectbox("Measure", numeric_cols, key="datamn_measure")
                    frame["Period"] = pd.to_numeric(frame[time_col].astype(str).str.extract(r"(\d{4})")[0], errors="coerce")
                    chart_data = frame.dropna(subset=["Period", value_col]).sort_values("Period")
                    if not chart_data.empty:
                        fig = px.line(chart_data, x="Period", y=value_col, markers=True,
                                      title=f"{chosen_value if category_cols else value_col} · {value_col}")
                        fig.update_xaxes(title="Year")
                        theme.show_chart(fig, "Historical infrastructure context; this series predates the modern web.", 320)
                    st.dataframe(frame.drop(columns="Period", errors="ignore"), use_container_width=True, hide_index=True)
                else:
                    st.dataframe(frame, use_container_width=True, hide_index=True)
                    st.caption("The CSV loaded. Use the source page to inspect units and any dataset-specific labels.")
                st.caption("Source: Data.mn, dataset credited to the National Statistics Office of Mongolia. "
                           "Fetched from the published CSV and cached in this session for 24 hours.")
                st.link_button("Open dataset and attribution", "https://data.mn/en/data/telecommunications-national")
            except Exception as error:
                st.error(f"Could not display the Data.mn dataset: {error}")
        else:
            st.caption("The dataset is fetched only after you select Load. Data.mn asks users to credit Data.mn and the "
                       "original source; its terms prohibit automated access that overloads the service.")
