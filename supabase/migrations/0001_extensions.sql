-- Extensions and shared helpers
create extension if not exists postgis;
create extension if not exists citext;
create extension if not exists moddatetime;

-- pg_cron is preloaded on Supabase; ignore if unavailable (e.g. bare Postgres in CI)
do $$ begin
  create extension if not exists pg_cron;
exception when others then
  raise notice 'pg_cron not available, skipping';
end $$;
