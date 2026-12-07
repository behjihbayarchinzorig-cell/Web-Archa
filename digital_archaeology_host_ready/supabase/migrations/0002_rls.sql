-- Row Level Security. The Streamlit app uses the public (anon) key and can only READ.
-- Workers use the service role key, which bypasses RLS, and must never reach the frontend.

alter table sources          enable row level security;
alter table domains          enable row level security;
alter table snapshots        enable row level security;
alter table changes          enable row level security;
alter table archive_captures enable row level security;
alter table collection_runs  enable row level security;
alter table research_tags    enable row level security;
alter table domain_tags      enable row level security;

-- Read-only policies for the frontend roles.
create policy "read sources"          on sources          for select to anon, authenticated using (true);
create policy "read domains"          on domains          for select to anon, authenticated using (true);
create policy "read snapshots"        on snapshots        for select to anon, authenticated using (true);
create policy "read changes"          on changes          for select to anon, authenticated using (true);
create policy "read archive captures" on archive_captures for select to anon, authenticated using (true);
create policy "read collection runs"  on collection_runs  for select to anon, authenticated using (true);
create policy "read research tags"    on research_tags    for select to anon, authenticated using (true);
create policy "read domain tags"      on domain_tags      for select to anon, authenticated using (true);
-- No insert, update or delete policies exist, so those operations are denied for anon/authenticated.

-- Belt and braces: remove write privileges at the grant level too.
revoke insert, update, delete, truncate on all tables in schema public from anon, authenticated;
grant select on all tables in schema public to anon, authenticated;

-- Extracted text lives in a PRIVATE Storage bucket named 'extracted-text'.
-- Create it in the dashboard (Storage > New bucket, public off) and add no policy for anon:
-- the app compares archived pages fetched from the Internet Archive, and reads change excerpts
-- from the `changes` table, so it never needs direct access to stored text.
