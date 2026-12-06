-- Seed rows for the data sources named in the brief. Review access_policy before production:
-- these are working notes, not legal confirmation. No domains are seeded on purpose;
-- domain lists must come from authoritative directories and be checked by a person.

insert into sources (source_name, source_type, base_url, access_policy, attribution_url) values
  ('Internet Archive Wayback CDX', 'wayback_cdx', 'https://web.archive.org/cdx/search/cdx',
   'Public index API. Use an identifying User-Agent, a low request rate and response caching. Review the Internet Archive terms before bulk use.',
   'https://web.archive.org/'),
  ('Common Crawl Index', 'common_crawl', 'https://index.commoncrawl.org/',
   'Public index API. Query individual URLs; do not download whole crawl files. Review Common Crawl terms of use.',
   'https://commoncrawl.org/')
on conflict (source_name) do nothing;
