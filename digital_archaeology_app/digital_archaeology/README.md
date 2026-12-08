# WEB THROUGH TIME

## Global Web Evolution & Mongolia's Digital History

Web Through Time is a research and visualization platform. Wayback is one evidence source; the product is the global and Mongolian research story. The two datasets share a schema but are analyzed as separate histories before comparison.

## Run the app

```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py          # run from inside this folder; Streamlit 1.50 or newer
```

| Research navigation | Purpose |
|---|---|
| Home | Project introduction and evidence coverage |
| Global Web | Global research chapter, periods, and measurement plan |
| Mongolia | Independent Mongolian digital history and archive coverage |
| Comparison | Dataset coverage comparison; adoption comparisons only when comparable features exist |
| Research & Data | Sources, collection method, definitions, limitations, and references |

The sidebar's **Evidence Tools** section retains capture search, capture timeline, website directory, archived text comparison, and the earlier analysis workbench. These are supporting research tools, not the product's main navigation.

To connect a database, copy `.streamlit/secrets.toml.example` to `.streamlit/secrets.toml` and fill in the URL and the **anon** key. The app refuses a service role key.

## Hosting

The project includes a Railway Docker deployment (`Dockerfile`, `railway.json`). Railway supplies the listening port at runtime; the container starts Streamlit on that port and exposes Streamlit's health endpoint. The archive and Research Lab source views work without Supabase credentials. Do not add a Supabase service-role key to the web service.

## What exists

| Part | File | Status |
|---|---|---|
| Research schema | `supabase/migrations/0004_web_through_time.sql` | written, **not run** against Supabase |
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
| Research chapters | `app.py`, `pages/observatory.py`, `global_web.py`, `mongolia.py`, `compare.py`, `research.py` | Phase 1 navigation and evidence coverage |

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

`data/domains_seed_TEMPLATE.csv` is for the older live-monitoring schema. The Web Through Time registry is `data/websites_seed.csv`: 32 queryable global domains (30 blueprint entries, with BBC and Twitter/X aliases split into hostnames) and 25 Mongolian domains (the 23 blueprint candidates plus 1212.mn and data.mn from the existing export). Founding context, expected capture windows, observed capture dates, provenance, and CDX verification status are separate fields.

## Web Through Time collection pipeline

The collector is separate from the app and never runs on page load. The registry crawl is metadata-only; it does not download HTML. The saved export retains the earlier 1212.mn and data.mn data and adds bounded CDX probes for montsame.mn and num.edu.mn. No global capture rows or page features have been added to the export.

```powershell
$env:DA_USER_AGENT = "WebThroughTime/1.0 (research; contact: you@example.org)"
python -m collector.web_through_time --seed data/websites_seed.csv
```

For the research registry, run `python -m collector.collect_registry_metadata --seed data/websites_seed.csv`. It queries Wayback CDX, collapses results to one capture per year, and selects up to three representative years within global G1–G5 or Mongolia M1–M5. It writes the sample and per-domain query outcomes to `data/web_through_time/wayback_capture_metadata.csv` and `wayback_registry_cdx_results.csv`; use `--max-domains N` for a limited run. Requests use delays and retries, but CDX can rate-limit or return the Internet Archive temporary-offline page. A failed query remains visibly unverified.

The broader `collector.web_through_time` pipeline can download selected HTML, extract features/CSS evidence, or render screenshots. Resume state is in `data/web_through_time/web_through_time.sqlite3`; captured HTML, features, CSS evidence, period availability, logs, and failures are stored beside it. Use `--metadata-only` to avoid page downloads. `--screenshots` requires Playwright Chromium; replay never falls back to a live site.

The PostgreSQL/Supabase schema for this independent dataset is `supabase/migrations/0004_web_through_time.sql`. The collector currently writes SQLite locally; loading those rows into Supabase is a separate deployment step. Language uses an HTML `lang` declaration when present and only marks Mongolian on a low-risk Cyrillic letter heuristic; otherwise it remains undetermined. Technology and design labels include evidence and confidence, and CSS measurements describe only retrieved stylesheets.

The current CSV has 2,497 metadata rows across four Mongolian domains. The five Montsame rows and five National University of Mongolia rows are bounded CDX probes, not full indexes. The Kima report supplied verified first-capture dates for w3.org and microsoft.com, but those records are not yet in the local capture CSV. The manifest and `wayback_registry_cdx_results.csv` record pending, successful, offline, and timed-out queries. No HTML, screenshots, or page features are included.

## Known gaps

- The SQL has not been run (no Postgres in the build environment).
- A full Wayback CDX sweep is still pending: some requests returned HTTP 503 Temporarily Offline and Microsoft/Golomt requests timed out. Expected date ranges are not treated as verified captures.
- No archived HTML, screenshots, or page feature rows were collected.
- The language detector is a heuristic: it recognises Mongolian Cyrillic by the letters Ү/ү and Ө/ө, and leaves other Cyrillic text undetermined.
- The legacy monitoring worker and RSS collection are not written yet; the Wayback research collector is available under `collector/web_through_time.py`.
- Common Crawl index lookup is available in Historical Archive. It lists records from one selected periodic crawl and shows WARC metadata; it does not fetch page payloads or indicate live availability.
- Research Lab → Mongolia context loads the NSO annual internet-use table and Data.mn's historical communications CSV on demand. Streamlit caches these reads for 24 hours; they are not written to Supabase and are clearly separated from website-history records.
- Streamlit and browser layout have not been reviewed after the research-navigation update.
- The Observatory feed only shows events that exist in the database. Until the worker runs there are none.

## Next

1. Run the app, then check the Historical Archive with one real domain against the Wayback Machine website.
2. Connect Supabase (Milestone 3) and test reads.
3. Candidate domain list, researched from authoritative directories, for approval.
4. Collection worker (`collector/`) and its scheduled GitHub Actions workflow.

