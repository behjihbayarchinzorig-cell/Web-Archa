-- DIGITAL ARCHAEOLOGY: core schema.
-- Run in the Supabase SQL editor, or with `supabase db push`.
-- Not yet executed against a live Supabase project: review before applying.

create or replace function set_updated_at() returns trigger
language plpgsql as $$
begin
  new.updated_at = now();
  return new;
end $$;

-- Where our data and domain lists come from, and what we know about their access rules.
create table sources (
  id               bigint generated always as identity primary key,
  source_name      text not null unique,
  source_type      text not null check (source_type in
                     ('wayback_cdx', 'common_crawl', 'rss', 'website', 'open_dataset', 'directory')),
  base_url         text not null,
  access_policy    text not null,   -- what was verified about terms, robots.txt and rate limits
  attribution_url  text,
  created_at       timestamptz not null default now()
);

create table domains (
  id                        bigint generated always as identity primary key,
  domain_name               text not null unique
                              check (domain_name = lower(domain_name) and domain_name !~ '^[a-z]+://' and domain_name !~ '/'),
  display_name              text not null,
  category                  text not null check (category in
                              ('government', 'news_media', 'education', 'technology', 'culture_heritage', 'other')),
  language                  text,                                  -- ISO 639-1, e.g. 'mn'
  country                   char(2) not null default 'MN',
  source_url                text not null,                         -- the directory or list this domain came from
  monitoring_enabled        boolean not null default false,        -- enable only after robots.txt and terms are checked
  collection_interval_hours integer not null default 12
                              check (collection_interval_hours between 6 and 24),
  last_collected_at         timestamptz,                           -- last successful collection
  created_at                timestamptz not null default now(),
  updated_at                timestamptz not null default now()
);
create trigger domains_updated_at before update on domains
  for each row execute function set_updated_at();
create index domains_category_idx on domains (category);
create index domains_monitoring_idx on domains (monitoring_enabled, last_collected_at);

-- Our own observations of live pages. A failed request is stored as an observation,
-- never interpreted as a website disappearing.
create table snapshots (
  id                  bigint generated always as identity primary key,
  domain_id           bigint not null references domains (id) on delete cascade,
  page_url            text not null,
  captured_at         timestamptz not null,
  collected_at        timestamptz not null default now(),
  http_status         integer check (http_status between 100 and 599),
  content_hash        text check (content_hash ~ '^[0-9a-f]{64}$'),  -- SHA-256 of normalised text
  extracted_text_path text,                                          -- object path in Supabase Storage
  source_type         text not null default 'website'
                        check (source_type in ('website', 'rss')),
  language            text,
  extraction_status   text not null check (extraction_status in
                        ('ok', 'empty', 'non_text', 'failed', 'timeout', 'blocked_by_robots')),
  check (extraction_status <> 'ok' or content_hash is not null)
);
create index snapshots_page_idx on snapshots (domain_id, page_url, collected_at desc);
create index snapshots_hash_idx on snapshots (content_hash);

create table changes (
  id                    bigint generated always as identity primary key,
  domain_id             bigint not null references domains (id) on delete cascade,
  previous_snapshot_id  bigint references snapshots (id) on delete set null,
  current_snapshot_id   bigint not null references snapshots (id) on delete cascade,
  detected_at           timestamptz not null default now(),
  similarity_score      numeric(5, 4) check (similarity_score between 0 and 1),
  added_text            text check (char_length(added_text) <= 20000),    -- excerpts, not full pages
  removed_text          text check (char_length(removed_text) <= 20000),
  change_type           text not null check (change_type in ('new_page', 'content_change', 'restored_access'))
);
-- One change event per snapshot: re-running a collection can never duplicate an event.
create unique index changes_current_snapshot_uidx on changes (current_snapshot_id);
create index changes_domain_idx on changes (domain_id, detected_at desc);

-- Historical evidence from archives. Kept apart from snapshots on purpose.
create table archive_captures (
  id                bigint generated always as identity primary key,
  domain_id         bigint not null references domains (id) on delete cascade,
  original_url      text not null,
  archive_timestamp timestamptz not null,
  archive_source    text not null check (archive_source in ('wayback', 'common_crawl')),
  mime_type         text,
  http_status       integer check (http_status between 100 and 599),
  archived_url      text not null,
  digest            text,
  discovered_at     timestamptz not null default now(),
  unique (archive_source, original_url, archive_timestamp)
);
create index archive_captures_domain_idx on archive_captures (domain_id, archive_timestamp);

create table collection_runs (
  id                 bigint generated always as identity primary key,
  started_at         timestamptz not null default now(),
  finished_at        timestamptz,
  domains_processed  integer not null default 0,
  snapshots_created  integer not null default 0,
  changes_detected   integer not null default 0,
  failed_requests    integer not null default 0,
  execution_status   text not null default 'running'
                       check (execution_status in ('running', 'success', 'partial', 'failed')),
  error_summary      text
);
create index collection_runs_finished_idx on collection_runs (finished_at desc);

create table research_tags (
  id        bigint generated always as identity primary key,
  name      text not null unique,
  category  text
);
create table domain_tags (
  domain_id bigint not null references domains (id) on delete cascade,
  tag_id    bigint not null references research_tags (id) on delete cascade,
  primary key (domain_id, tag_id)
);
