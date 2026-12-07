-- Seed rows for the data sources named in the brief. Review access_policy before production:
-- these are working notes, not legal confirmation. No domains are seeded on purpose;
-- domain lists must come from authoritative directories and be checked by a person.

insert into sources (source_name, source_type, base_url, access_policy, attribution_url) values
  ('Internet Archive Wayback CDX', 'wayback_cdx', 'https://web.archive.org/cdx/search/cdx',
   'Public index API. Use an identifying User-Agent, a low request rate and response caching. Review the Internet Archive terms before bulk use.',
   'https://web.archive.org/'),
  ('Common Crawl Index', 'common_crawl', 'https://index.commoncrawl.org/',
   'Public index API. Query individual URLs; do not download whole crawl files. Review Common Crawl terms of use.',
   'https://commoncrawl.org/'),
  ('Mongolia National Statistics Office (1212.mn)', 'open_dataset', 'https://data.1212.mn/api/v1/',
   'Official open-data API returns JSON/XML. Attribute the NSO; maximum one request per second per IP; do not imply NSO endorsement or misrepresent the statistics. Confirm the selected table and current terms before caching or republishing values.',
   'https://www.1212.mn/en/terms_of_use'),
  ('Data.mn', 'open_dataset', 'https://data.mn/en/data',
   'Public catalog offers downloadable datasets. Attribute Data.mn and the original source. Each dataset retains its underlying source license; review the dataset page and terms before copying. Do not use automated tools to overload the service.',
   'https://data.mn/en/terms')
on conflict (source_name) do nothing;
