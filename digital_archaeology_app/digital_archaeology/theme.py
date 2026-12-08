"""
Visual identity for DIGITAL ARCHAEOLOGY.

Two environments, as in the brief:
  OBSERVATORY  dark charcoal and navy, muted teal and blue, monospaced data (a research control room)
  ARCHIVE      light paper, serif headings, readable records (a digital museum)

Streamlit has one global theme (.streamlit/config.toml, dark). Each page calls apply() at its
top, which injects the CSS for its environment; the Archive environment overrides the colours.
The Archive overrides target Streamlit's own widget markup and have NOT yet been checked in a
browser: if a widget looks wrong on a light page, that is where to look.

Every piece of text that comes from data is HTML-escaped before it reaches the page.
"""
from __future__ import annotations

import html

import pandas as pd
import streamlit as st

OBSERVATORY = {
    "bg": "#F3EEE3", "panel": "#FBF8F0", "line": "#D9CDB9", "text": "#30291F", "muted": "#71685B",
    "accent": "#9A6B3F", "accent2": "#B48C61", "head_font": "'Source Serif 4', Georgia, serif",
    "body_font": "'Source Sans 3', 'Segoe UI', sans-serif",
}
ARCHIVE = OBSERVATORY
EVENT_COLORS = {
    "NEW PAGE": "#8D6A46", "CONTENT CHANGE": "#A47A50", "ARCHIVE DISCOVERY": "#B48C61",
    "COLLECTION FAILURE": "#9B6555", "RESTORED ACCESS": "#7D8060",
}

_BASE = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Source+Serif+4:opsz,wght@8..60,400;8..60,600&family=Source+Sans+3:wght@400;500;600;700&display=swap');
.stApp { background: __bg__; color: __text__; font-family: __body_font__; }
[data-testid="stHeader"] { background: __bg__; }
.block-container { max-width: 1260px; padding: 2.2rem 2rem 5rem; }
.stApp h1, .stApp h2, .stApp h3 { font-family: __head_font__; color: __text__; font-weight: 600; letter-spacing: -.005em; }
.stApp h1 { font-size: clamp(2rem, 4.5vw, 3rem); margin-bottom: .3rem; line-height: 1.1; }
.stApp h2 { font-size: 1.45rem; margin-top: 2.6rem; padding-top: 1rem; border-top: 1px solid __line__; }
.stApp h3 { font-size: 1.15rem; margin-top: 1.4rem; }
.stApp p, .stApp li, .stApp label, .stApp .stMarkdown { color: __text__; }
.stApp [data-testid="stCaptionContainer"], .stApp small { color: __muted__; }
a, .stApp a, .stApp a:visited { color: #795638 !important; text-underline-offset: 3px; }
.stApp a:hover { color: #51391F !important; }
.da-eyebrow { font-family: 'IBM Plex Mono', monospace; font-size: .78rem; color: __accent__; letter-spacing: .06em; text-transform: uppercase; margin-bottom: .5rem; }
.da-deck { color: __muted__; font-size: 1.08rem; max-width: 42em; line-height: 1.55; margin: 0 0 1.4rem; }
.da-note { border: 1px solid __line__; border-left: 3px solid __accent__; background: __panel__; padding: .75rem 1rem; margin: 1rem 0 1.6rem; font-size: .95rem; line-height: 1.55; color: __text__; }
.da-note.warn { border-left-color: #D0A24F; }
.da-preview { background: #D0A24F; color: #1A1405; padding: .55rem 1rem; font-weight: 600; font-size: .92rem; margin: 0 0 1.4rem; }
.da-empty { border: 1px dashed __line__; padding: 1.4rem 1.2rem; color: __muted__; background: __panel__; line-height: 1.55; }
.da-empty b { color: __text__; }
.da-table-wrap { overflow-x: auto; border: 1px solid __line__; background: __panel__; }
.da-table { width: 100%; border-collapse: collapse; font-size: .9rem; }
.da-table th { text-align: left; font-weight: 600; color: __muted__; padding: .55rem .8rem; border-bottom: 1px solid __line__; white-space: nowrap; }
.da-table td { padding: .5rem .8rem; border-bottom: 1px solid __line__; vertical-align: top; overflow-wrap: anywhere; }
.da-feed-row { display: grid; grid-template-columns: 12.5rem 1fr; gap: .2rem 1rem; padding: .8rem 0; border-bottom: 1px solid __line__; }
.da-feed-meta { font-family: 'IBM Plex Mono', monospace; font-size: .8rem; color: __muted__; }
.da-badge { display: inline-block; font-family: 'IBM Plex Mono', monospace; font-size: .7rem; font-weight: 500; letter-spacing: .05em; padding: .12rem .45rem; border: 1px solid; border-radius: 2px; margin-right: .5rem; white-space: nowrap; }
.da-domain { font-weight: 600; }
.da-panel { background: __panel__; border: 1px solid __line__; padding: 1rem 1.2rem; }
.da-panel p.blk { margin: 0 0 .55rem; padding: .25rem .4rem; line-height: 1.55; font-size: .95rem; overflow-wrap: anywhere; }
.da-panel p.blk.gap { min-height: 1.6rem; background: repeating-linear-gradient(135deg, transparent 0 6px, __line__ 6px 7px); opacity: .55; }
.da-panel p.removed, .da-panel del { background: rgba(190,70,60,.18); text-decoration: none; }
.da-panel p.added, .da-panel ins { background: rgba(60,160,110,.2); text-decoration: none; }
.da-panel p.modified { border-left: 3px solid #D0A24F; }
.da-panel-title { font-weight: 600; margin-bottom: .6rem; }
.da-source-card { min-height: 112px; padding: 1rem 1.1rem; margin: .25rem 0 1rem; background: __panel__; border: 1px solid __line__; border-top: 3px solid __accent__; }
.da-source-kicker { font: 500 .7rem 'IBM Plex Mono', monospace; color: __accent__; letter-spacing: .08em; margin-bottom: .55rem; }
.da-source-title { color: __text__; font-size: 1.14rem; font-weight: 600; line-height: 1.3; }
.da-source-desc { color: __muted__; font-size: .9rem; margin-top: .45rem; line-height: 1.4; }
.da-observatory-start { background: transparent; border: 0; border-left: 3px solid #A47A50; border-radius: 0; padding: .5rem 0 .5rem clamp(1rem, 2.5vw, 2rem); margin: .5rem 0 1.25rem; }
.da-observatory-start .kicker { font: 600 .74rem 'Source Sans 3', sans-serif; color: #765333; letter-spacing: .12em; text-transform: uppercase; }
.da-observatory-start .title { font: 600 clamp(1.55rem, 3vw, 2.35rem) 'Source Serif 4', Georgia, serif; color: #30291F; margin: .5rem 0; line-height: 1.16; }
.da-observatory-start .copy { color: #554A3B; max-width: 54rem; font-size: 1.02rem; line-height: 1.65; }
.da-feature { background: __panel__; border: 1px solid __line__; border-radius: 12px; padding: 1.1rem; }
.da-photo-credit { color: __muted__; font-size: .78rem; line-height: 1.45; margin-top: .5rem; }
.da-story { max-width: 52rem; font-size: 1.08rem; line-height: 1.72; color: #50483D; }
.da-callout { background: #EDE3D2; border-left: 4px solid #A47A50; padding: 1rem 1.1rem; border-radius: 0 8px 8px 0; line-height: 1.6; margin: .7rem 0 1.2rem; }
.da-story-lede { max-width: 52rem; font: 400 clamp(1.2rem, 2.2vw, 1.65rem)/1.55 'Source Serif 4', Georgia, serif; color: #50483D; padding: 1.1rem 0 1.4rem; border-bottom: 1px solid __line__; margin-bottom: 1.4rem; }
.da-story-prose { max-width: 52rem; font-size: 1.04rem; line-height: 1.75; color: #50483D; margin: .2rem 0 1.1rem; }
.da-story-claim { max-width: 52rem; padding: 1rem 1.2rem; margin: 1rem 0 1.7rem; border-left: 4px solid #A47A50; background: #EDE3D2; font-size: 1rem; line-height: 1.6; }
.da-story-claim strong { display: block; font: 600 2.3rem/1.1 'Source Serif 4', Georgia, serif; color: #30291F; margin: .2rem 0 .35rem; }
.da-story-claim-label { display: block; font: 600 .7rem 'Source Sans 3', sans-serif; color: #795638; letter-spacing: .12em; }
[data-testid="stPlotlyChart"] { margin: 1rem 0 .25rem; }
[data-testid="stMetric"] { background: transparent; border: 0; border-top: 1px solid __line__; border-radius: 0; padding: .65rem .25rem; }
[data-testid="stMetricValue"] { font-family: __head_font__; font-size: 2rem; }
[data-testid="stMetricLabel"] p { color: __muted__; }
.stApp button, .stApp [data-testid="stBaseButton-secondary"], .stApp [data-testid="stBaseButton-primary"] { background: #E8DDC9 !important; color: #30291F !important; border: 1px solid #CABA9E !important; box-shadow: none !important; }
.stApp button:hover, .stApp [data-testid="stBaseButton-secondary"]:hover, .stApp [data-testid="stBaseButton-primary"]:hover { background: #D9C7A9 !important; color: #30291F !important; border-color: #B9A585 !important; }
.stApp [data-testid="stPageLink-NavLink"] { background: #E8DDC9 !important; color: #30291F !important; border: 1px solid #CABA9E !important; border-radius: 7px !important; }
.stApp [data-testid="stPageLink-NavLink"]:hover { background: #D9C7A9 !important; color: #30291F !important; }
.stApp button:focus-visible { outline: 2px solid #9A6B3F !important; outline-offset: 2px; }
.stApp [data-testid="stPageLink-NavLink"] { color: #30291F !important; }
.stApp [data-baseweb="select"] > div, .stApp [data-baseweb="input"] > div, .stApp input, .stApp textarea { background: #FBF8F0 !important; color: #30291F !important; border-color: #CABA9E !important; }
.stApp [data-baseweb="tab"] { color: __muted__; }
.stApp [data-baseweb="tab"][aria-selected="true"] { color: #30291F; background: #E8DDC9; }
@media (max-width: 700px) { .block-container { padding: 1.3rem 1rem 3.5rem; } .da-feed-row { grid-template-columns: 1fr; } }
@media (prefers-reduced-motion: reduce) { * { animation: none !important; transition: none !important; } }
</style>
"""

# Overrides that make Streamlit's own widgets readable on the light Archive background.
_LIGHT_WIDGETS = """
<style>
.stApp input, .stApp textarea, .stApp [data-baseweb="select"] > div, .stApp [data-baseweb="input"] > div {
  background: #FFFFFF !important; color: #1E1B16 !important; border-color: #D9D3C7 !important; }
.stApp .stButton button, .stApp .stDownloadButton button { background: #1E1B16; color: #FFFFFF; border: 0; }
.stApp .stButton button:hover { background: #1F6F6B; color: #FFFFFF; }
.stApp [data-baseweb="tab"] { color: #6B6558; }
.stApp [data-baseweb="tab"][aria-selected="true"] { color: #1E1B16; }
.stApp [data-testid="stExpander"] { border-color: #D9D3C7; background: #FFFFFF; }
</style>
"""


def apply(mode: str) -> dict:
    """Inject the CSS for 'observatory' or 'archive' and return that palette."""
    palette = OBSERVATORY if mode == "observatory" else ARCHIVE
    css = _BASE
    for key, value in palette.items():
        css = css.replace(f"__{key}__", value)
    st.markdown(css, unsafe_allow_html=True)
    st.session_state["_palette"] = palette
    return palette


def palette() -> dict:
    return st.session_state.get("_palette", OBSERVATORY)


def header(eyebrow: str, title: str, deck: str) -> None:
    st.markdown(f'<div class="da-eyebrow">{html.escape(eyebrow)}</div>', unsafe_allow_html=True)
    st.markdown(f"# {title}")
    st.markdown(f'<p class="da-deck">{html.escape(deck)}</p>', unsafe_allow_html=True)


def note(text: str, warn: bool = False) -> None:
    """Plain-text note (escaped)."""
    st.markdown(f'<div class="da-note{" warn" if warn else ""}">{html.escape(text)}</div>', unsafe_allow_html=True)


def empty_state(title: str, detail: str) -> None:
    st.markdown(f'<div class="da-empty"><b>{html.escape(title)}</b><br>{html.escape(detail)}</div>',
                unsafe_allow_html=True)


def preview_banner(text: str) -> None:
    st.markdown(f'<div class="da-preview">{html.escape(text)}</div>', unsafe_allow_html=True)


def badge(event_type: str) -> str:
    color = EVENT_COLORS.get(event_type, "#8A97AB")
    return (f'<span class="da-badge" style="color:{color};border-color:{color}">'
            f'{html.escape(event_type)}</span>')


def safe_link(url) -> str | None:
    return url if isinstance(url, str) and url.startswith(("http://", "https://")) else None


def html_table(df: pd.DataFrame, link_columns: tuple[str, ...] = (), max_rows: int = 300) -> str:
    """Readable table with escaped cells. Columns in link_columns become 'Open' links."""
    head = "".join(f"<th>{html.escape(str(c))}</th>" for c in df.columns)
    body = []
    for _, row in df.head(max_rows).iterrows():
        cells = []
        for col in df.columns:
            value = row[col]
            if col in link_columns and safe_link(value):
                cells.append(f'<td><a href="{html.escape(value)}" target="_blank" rel="noopener noreferrer">Open</a></td>')
            else:
                cells.append(f"<td>{'' if pd.isna(value) else html.escape(str(value))}</td>")
        body.append("<tr>" + "".join(cells) + "</tr>")
    more = f'<p class="da-feed-meta">Showing {max_rows} of {len(df)} rows.</p>' if len(df) > max_rows else ""
    return f'<div class="da-table-wrap"><table class="da-table"><tr>{head}</tr>{"".join(body)}</table></div>{more}'


def style_fig(fig, height: int = 380):
    """Colour a Plotly figure for the current environment."""
    p = palette()
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(251,248,240,0.68)", height=height,
        font=dict(family="Source Sans 3, sans-serif", color=p["text"], size=14),
        margin=dict(l=10, r=10, t=45, b=10), legend_title_text=None,
        colorway=["#8A5D38", "#A77C54", "#C2A27A", "#D1BC9D", "#735E49", "#B4936A"],
        title_font=dict(family="Source Serif 4, Georgia, serif", color=p["text"], size=21),
        hoverlabel=dict(bgcolor="#FBF8F0", bordercolor="#CABA9E", font_color="#30291F"),
    )
    # Plotly Express assigns defaults directly to traces; recolor those too so every page
    # stays in the requested warm beige / brown family.
    warm_colors = ["#8A5D38", "#A77C54", "#C2A27A", "#D1BC9D", "#735E49", "#B4936A"]
    for index, trace in enumerate(fig.data):
        color = warm_colors[index % len(warm_colors)]
        if getattr(trace, "line", None) is not None:
            trace.update(line_color=color)
        if getattr(trace, "marker", None) is not None:
            trace.update(marker_color=color)
    fig.update_xaxes(gridcolor=p["line"], linecolor=p["line"], zerolinecolor=p["line"])
    fig.update_yaxes(gridcolor=p["line"], linecolor=p["line"], zerolinecolor=p["line"])
    return fig


def show_chart(fig, how_to_read: str, height: int = 380) -> None:
    st.plotly_chart(style_fig(fig, height), width="stretch")
    st.caption(how_to_read)

