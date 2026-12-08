-- Separate, comparable research datasets for the Web Through Time pipeline.
-- Apply after 0001_schema.sql. Historical captures stay separate from live sites.
create table research_websites (
  website_id bigint generated always as identity primary key,
  domain text not null,
  website_name text,
  country text,
  dataset_type text not null check (dataset_type in ('global','mongolia')),
  industry text not null,
  description text,
  source_url text not null,
  unique (dataset_type, domain)
);
create table research_captures (
  capture_id bigint generated always as identity primary key,
  website_id bigint not null references research_websites on delete cascade,
  timestamp char(14) not null,
  year integer not null,
  original_url text not null,
  archive_url text not null,
  mime_type text,
  status_code integer,
  digest text,
  content_length bigint,
  collection_status text not null,
  html_storage_path text,
  unique (website_id, timestamp, original_url)
);
create index research_captures_year_idx on research_captures(year, website_id);
create table research_page_features (
  capture_id bigint primary key references research_captures on delete cascade,
  page_title text,
  meta_description text,
  heading_count integer,
  paragraph_count integer,
  link_count integer,
  image_count integer,
  script_count integer,
  stylesheet_count integer,
  form_count integer,
  table_count integer,
  iframe_count integer,
  navigation_count integer,
  semantic_element_count integer,
  text_length integer,
  html_size bigint,
  text_to_html_ratio numeric,
  internal_links integer,
  external_links integer,
  viewport_present boolean,
  responsive_indicators jsonb not null default '[]',
  detected_technologies jsonb not null default '[]',
  features jsonb not null default '{}'
);
create table research_design_features (
  capture_id bigint primary key references research_captures on delete cascade,
  features jsonb not null default '{}',
  evidence jsonb not null default '[]',
  completeness_note text
);
create table research_current_sites (
  current_id bigint generated always as identity primary key,
  website_id bigint not null references research_websites on delete cascade,
  collected_at timestamptz not null,
  current_url text not null,
  status_code integer,
  features jsonb not null default '{}',
  collection_status text not null
);
create table research_collection_failures (
  failure_id bigint generated always as identity primary key,
  website_id bigint references research_websites on delete set null,
  timestamp char(14),
  stage text not null,
  error text not null,
  recorded_at timestamptz not null default now()
);
create table research_screenshots (
  capture_id bigint primary key references research_captures on delete cascade,
  screenshot_storage_path text,
  width integer,
  height integer,
  captured_at timestamptz not null,
  status text not null,
  error text
);
