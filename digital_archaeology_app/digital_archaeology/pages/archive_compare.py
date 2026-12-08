"""Evidence tool: compare two archived snapshots of one page, side by side."""
import html

import pandas as pd
import streamlit as st

import services
import theme
from core import change_detection as cd, diff_render

theme.apply("archive")
theme.header("EVIDENCE TOOL · TEXT COMPARISON", "What changed between two captures",
             "Pick two archived captures of the same page. The lab compares their text and highlights what "
             "was added, removed or modified. It does not compare layout, images or site structure.")
services.show_preview_banner_if_needed()

loaded = services.loaded_captures()
if not loaded or not loaded["captures"]:
    theme.empty_state("No captures loaded", "Load a domain in the Historical Archive or the Timeline first.")
    st.page_link("pages/archive.py", label="Go to the Historical Archive")
    st.stop()

captures = loaded["captures"]
per_url = pd.Series([c.original_url for c in captures]).value_counts()
per_url = per_url[per_url >= 2]
if per_url.empty:
    theme.empty_state("No page has two captures yet",
                      "Comparison needs at least two captures of the same page address. Retrieve more captures "
                      "with 'Every capture' or 'One per day' detail.")
    st.stop()

pick = st.session_state.pop("compare_pick", None)
urls = list(per_url.index)
url = st.selectbox("Page address", urls, index=urls.index(pick[0]) if pick and pick[0] in urls else 0,
                   format_func=lambda u: f"{u}  ({per_url[u]} captures)")
options = sorted((c for c in captures if c.original_url == url), key=lambda c: c.archive_timestamp)
labels = {c.archive_timestamp: f"{c.captured_at:%Y-%m-%d %H:%M}  (HTTP {c.http_status or 'unknown'})" for c in options}
stamps = list(labels)
index_a = stamps.index(pick[1]) if pick and pick[1] in stamps else 0
index_b = stamps.index(pick[2]) if pick and pick[2] in stamps else len(stamps) - 1
col_a, col_b = st.columns(2)
stamp_a = col_a.selectbox("Capture A (older)", stamps, index=index_a, format_func=labels.get)
stamp_b = col_b.selectbox("Capture B (newer)", stamps, index=index_b, format_func=labels.get)

if st.button("Compare these captures"):
    if stamp_a == stamp_b:
        st.warning("Choose two different captures.")
        st.stop()
    with st.spinner("Downloading both captures from the Internet Archive..."):
        a, b = services.archived_text(stamp_a, url), services.archived_text(stamp_b, url)
    for name, result in (("A", a), ("B", b)):
        if result["error"]:
            st.error(f"Capture {name}: {result['error']}")
    if a["error"] or b["error"]:
        st.stop()

    diff = cd.diff_texts(a["text"], b["text"])
    st.session_state["last_compare_text"] = b["text"]
    cap_a = next(c for c in options if c.archive_timestamp == stamp_a)
    cap_b = next(c for c in options if c.archive_timestamp == stamp_b)

    st.markdown("## Result")
    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric("Text similarity", f"{diff.similarity:.0%}")
    m2.metric("Blocks added", len(diff.added))
    m3.metric("Blocks removed", len(diff.removed))
    m4.metric("Blocks modified", len(diff.modified))
    m5.metric("Blocks unchanged", diff.unchanged_blocks)
    st.caption(f"About {diff.changed_chars:,} characters differ. Similarity weighs blocks by their length. "
               "A block is one paragraph, heading or list item.")
    if cap_a.digest and cap_a.digest == cap_b.digest:
        theme.note("The Internet Archive reports the same content digest for both captures, so the stored pages are identical.")
    theme.note("This compares extracted text only. Layout, images, scripts and structure may have changed "
               "even when the text is identical, and navigation and footer text is left out.")

    left, right, truncated = diff_render.render_side_by_side(diff)
    st.markdown("## Side by side")
    left_col, right_col = st.columns(2)
    for column, label, cap, body, result in ((left_col, "Capture A", cap_a, left, a), (right_col, "Capture B", cap_b, right, b)):
        with column:
            st.markdown(f'<div class="da-panel"><div class="da-panel-title">{label}: {cap.captured_at:%Y-%m-%d %H:%M} UTC'
                        f'<br><span class="da-feed-meta">{html.escape(result["title"] or "untitled page")}</span></div>{body}</div>',
                        unsafe_allow_html=True)
            st.markdown(f'<a href="{html.escape(cap.archived_url)}" target="_blank" rel="noopener noreferrer">'
                        f'Open the original archived capture</a>', unsafe_allow_html=True)
    if truncated:
        st.caption("Only the first 400 blocks are shown. The statistics above cover the whole page.")
    st.markdown('<p class="da-feed-meta">Legend: <span class="da-panel"><del>removed</del></span> '
                '<span class="da-panel"><ins>added</ins></span> modified blocks have an amber edge.</p>',
                unsafe_allow_html=True)
