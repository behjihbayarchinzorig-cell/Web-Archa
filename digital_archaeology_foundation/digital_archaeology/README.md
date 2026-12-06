# DIGITAL ARCHAEOLOGY: Mongolian Digital Heritage Observatory

Research question: how has Mongolia's digital ecosystem evolved, and what information is changing, disappearing or being preserved?

This repository currently holds the **foundation layer** only. There is no Streamlit app, no collection worker and no domain list yet.

## What exists

| Part | File | Status |
|---|---|---|
| Database schema | `supabase/migrations/0001_schema.sql` | written, **not run** against Supabase |
| Row Level Security (read-only for the frontend) | `0002_rls.sql` | written, **not run** |
| Source seed rows | `0003_seed_sources.sql` | written, **not run**; review the access notes |
| Text extraction, normalization, SHA-256 fingerprint, language heuristic | `core/text_utils.py` | unit-tested |
| Block-level diff, similarity score, change classification | `core/change_detection.py` | unit-tested |
| Wayback CDX client (timeouts, retries, rate limit, cache) | `core/wayback.py` | parsing and retry logic unit-tested; **never called the live service** |
| Archive statistics (captures per year, gaps) | `core/archive_stats.py` | unit-tested |
| Credentials split (frontend read-only, worker write) | `config.py` | written |

```bash
python -m unittest discover -s tests -v     # 30 tests, no network needed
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

1. Create a Supabase project and run the three migrations in order (SQL editor, or `supabase db push`).
2. In Storage, create a **private** bucket named `extracted-text`.
3. Frontend secrets (Streamlit): `SUPABASE_URL`, `SUPABASE_ANON_KEY`. The anon key can only read.
4. Worker secrets (GitHub Actions, later): `SUPABASE_URL`, `SUPABASE_SERVICE_KEY`. Never put the service key in Streamlit.
5. Set `DA_USER_AGENT` to a string with a contact address, so the Internet Archive and websites can identify the project.

## Domain list

No domains are seeded. `data/domains_seed_TEMPLATE.csv` shows the columns. Every domain needs a `source_url` pointing to the directory or list it came from. `monitoring_enabled` defaults to **false**: switch it on only after reading the site's robots.txt and terms.

## Known gaps

- The SQL has not been run (no Postgres in the build environment).
- The CDX `filter` syntax for status codes and the parameters in `core/wayback.py` follow the public CDX documentation as I know it. They need one real query to confirm.
- The language detector is a heuristic: it recognises Mongolian Cyrillic by the letters Ү/ү and Ө/ө, and leaves other Cyrillic text undetermined.
- Common Crawl, RSS and the collection worker are not written yet.

## Next

1. Collection worker (`collector/`) and its scheduled GitHub Actions workflow.
2. Candidate domain list, researched from authoritative directories, for you to approve.
3. Streamlit app: Observatory, Domain Explorer, Historical Archive, Timeline, Comparison Lab, Research Lab.
