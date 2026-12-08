# DIGITAL ARCHAEOLOGY: Mongolian Digital Heritage Observatory

Research question: how has Mongolia's digital ecosystem evolved, and what information is changing, disappearing or being preserved?

This repository holds the **foundation layer** (database schema and core logic), a standalone Wayback research collector, and the **Streamlit web app shell** with all six sections.

## Run the app

```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py          # run from inside this folder; Streamlit 1.50 or newer
```

| Section | Works without a database? | Data source |
|---|---|---|
| Observatory | No: shows an empty state | Supabase (read-only) |
| Domain Explorer | No, except "open any domain in the archive" | Supabase (read-only) |
| Historical Archive | **Yes** | Internet Archive CDX or a selected Common Crawl index, queried live from your machine |
| Timeline | **Yes** (needs captures loaded) | Internet Archive CDX |
| Comparison Lab | **Yes** (needs captures loaded) | Internet Archive archived pages |
| Research Lab | Mongolian text and Mongolia context tabs: yes; archive-analysis tabs need the database | Supabase, live NSO API, Data.mn CSV, or pasted text |

The sidebar switch **UI preview with sample data** fills the database-backed pages with invented records (domains end in `.invalid`) so the layout can be judged. A banner is shown on every page while it is on. Nothing in that mode is real.

To connect a database, copy `.streamlit/secrets.toml.example` to `.streamlit/secrets.toml` and fill in the URL and the **anon** key. The app refuses a service role key.

## What exists

| Part | File | Status |
|---|---|---|
| Database schema | `supabase/migrations/0001_schema.sql`, `0004_web_through_time.sql` | written, **not run** against Supabase |
| Row Level Security (read-only for the frontend) | `0002_rls.sql` | written, **not run** |
| Source seed rows | `0003_seed_sources.sql` | written, **not run**; review the access notes |
| Text extraction, normalization, SHA-256 fingerprint, language heuristic | `core/text_utils.py` | unit-tested |
| Block-level diff, similarity score, change classification | `core/change_detection.py` | unit-tested |
| Wayback CDX client (timeouts, retries, rate limit, cache) | `core/wayback.py` | parsing and retry logic unit-tested; **never called the live service** |
| Archive statistics (captures per year, gaps) | `core/archive_stats.py` | unit-tested |
| Credentials split (frontend read-only, worker write) | `config.py` | written |
| Read-only Supabase layer, refuses service keys | `data_access/supabase_rest.py`, `queries.py` | unit-tested with a fake HTTP session; **never connected to a real project** |
| Side-by-side diff rendering, domain cleanup, Mongolian text statistics | `core/diff_render.py`, `domain_utils.py`, `text_analysis.py` | unit-tested |
| Theme: dark Observatory, light Archive | `theme.py` | **not yet checked in a browser** |
| App shell and six pages | `app.py`, `pages/`, `services.py` | run end to end against a stubbed Streamlit; **never run in real Streamlit** |

```bash
python -m unittest discover -s tests -v     # 46 tests, no network needed
```

## Rules the code enforces

- **Historical evidence and live observations live in different tables.** `archive_captures` holds archive records; `snapshots` and `changes` hold only what our own worker observed. A live change is never stored as an archive discovery.
- **A failed request is an observation.** Timeouts, 403s, 404s and robots.txt blocks are stored as snapshots with an `extraction_status`, and never produce a change event. Only a later success after one produces `restored_access`.
- **A different hash is not enough.** A change event needs a meaningful text difference: whitespace-only, number-only (counters, dates) and very small differences are stored as a new baseline without an event.
- **No duplicate events.** Identical content stores nothing, and a unique index allows one change event per snapshot.
- **Gaps are shown, not filled.** `archive_stats` reports years with zero captures. These mean the archive holds nothing for that year, not that the site did not exist.
- **The first visit to a domain is a baseline**, not a "new page" event.
- **Text comparisons are text-only.** They say nothing about layout, images or structure.

## Setup

1. Create a Supabase project and run the migrations in order (SQL editor, or `supabase db push`).
2. In Storage, create a **private** bucket named `extracted-text`.
3. Frontend secrets (Streamlit): `SUPABASE_URL`, `SUPABASE_ANON_KEY`. The anon key can only read.
4. Worker secrets (GitHub Actions, later): `SUPABASE_URL`, `SUPABASE_SERVICE_KEY`. Never put the service key in Streamlit.
5. Set `DA_USER_AGENT` to a string with a contact address, so the Internet Archive and websites can identify the project.

## Domain list

No domains are seeded. `data/domains_seed_TEMPLATE.csv` shows the columns. Every domain needs a `source_url` pointing to the directory or list it came from. `monitoring_enabled` defaults to **false**: switch it on only after reading the site's robots.txt and terms.

## Web Through Time research collection

Run the historical data collector separately from the app. The curated list is in `data/websites_seed.csv`; `dataset_type` keeps global and Mongolian websites separate. The collector pages through Wayback CDX records, samples captures across available periods, saves HTML and extracted features locally, and resumes from SQLite state.

```powershell
$env:DA_USER_AGENT = "WebThroughTime/1.0 (research; contact: you@example.org)"
python -m collector.web_through_time --seed data/websites_seed.csv
```

Use `--metadata-only` to collect only archive metadata, `--include-current` to keep live homepage observations in a separate table, or `--screenshots` with Playwright Chromium installed. Collection output goes under `data/web_through_time/`. `wayback_capture_metadata.csv` contains the existing 2,487 CDX records for `1212.mn` and `data.mn`; `wayback_representative_captures.csv` contains 24 sampled rows. The manifest records that archived HTML and feature measurements were unavailable when this export was made. No missing periods or feature values were fabricated. The PostgreSQL/Supabase schema is `supabase/migrations/0004_web_through_time.sql`.

## Known gaps

- The SQL has not been run (no Postgres in the build environment).
- The CDX `filter` syntax for status codes and the parameters in `core/wayback.py` follow the public CDX documentation as I know it. They need one real query to confirm.
- The language detector is a heuristic: it recognises Mongolian Cyrillic by the letters Ү/ү and Ө/ө, and leaves other Cyrillic text undetermined.
- RSS and the legacy live-monitoring worker are not written yet; the Wayback research collector is available at `collector/web_through_time.py`.
- Common Crawl index lookup is available in Historical Archive. It lists records from one selected periodic crawl and shows WARC metadata; it does not fetch page payloads or indicate live availability.
- Research Lab → Mongolia context loads the NSO annual internet-use table and Data.mn's historical communications CSV on demand. Streamlit caches these reads for 24 hours; they are not written to Supabase and are clearly separated from website-history records.
- The light Archive theme overrides Streamlit's widget styles; if a widget looks wrong on a light page, check the `_LIGHT_WIDGETS` block in `theme.py`.
- `st.navigation(position="top")` needs a recent Streamlit; older versions fall back to the sidebar menu.
- The Observatory feed only shows events that exist in the database. Until the worker runs there are none.

## Next

1. Run the app, then check the Historical Archive with one real domain against the Wayback Machine website.
2. Connect Supabase (Milestone 3) and test reads.
3. Candidate domain list, researched from authoritative directories, for approval.
4. Collection worker (`collector/`) and its scheduled GitHub Actions workflow.
