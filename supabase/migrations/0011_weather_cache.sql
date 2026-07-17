-- server-side weather cache, accessed only via service role in the API route
create table public.weather_cache (
  grid_key text primary key,
  payload jsonb not null,
  fetched_at timestamptz not null default now()
);

alter table public.weather_cache enable row level security;
-- no policies: only the service role (bypasses RLS) reads/writes

do $$ begin
  perform cron.schedule(
    'purge-weather-cache', '15 4 * * *',
    $cron$delete from public.weather_cache where fetched_at < now() - interval '24 hours'$cron$
  );
exception when others then
  raise notice 'pg_cron not available, skipping schedule';
end $$;
