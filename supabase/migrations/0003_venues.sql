create table public.stadtteile (
  id serial primary key,
  name text unique not null,
  geom geometry (MultiPolygon, 4326)
);

create index stadtteile_geom_idx on public.stadtteile using gist (geom);

alter table public.stadtteile enable row level security;
create policy "stadtteile public read" on public.stadtteile
  for select to anon, authenticated using (true);

create table public.venues (
  id uuid primary key default gen_random_uuid(),
  slug text unique not null,
  name text not null,
  category text not null check (category in ('bar', 'pub', 'biergarten', 'restaurant', 'cafe')),
  lat double precision not null,
  lng double precision not null,
  location geography (Point, 4326) generated always as
    (st_setsrid(st_makepoint(lng, lat), 4326)::geography) stored,
  address text,
  website text,
  stadtteil_id int references public.stadtteile (id),
  osm_id bigint unique,
  osm_tags jsonb,
  has_terrace boolean not null default false,
  terrace_azimuth smallint check (terrace_azimuth between 0 and 359),
  terrace_horizon_elevation smallint not null default 10,
  verified boolean not null default false,
  claimed_by uuid references public.profiles (id),
  is_active boolean not null default true,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create index venues_location_idx on public.venues using gist (location);
create index venues_stadtteil_idx on public.venues (stadtteil_id);
create index venues_category_idx on public.venues (category);

create trigger venues_updated_at
  before update on public.venues
  for each row execute function moddatetime (updated_at);

alter table public.venues enable row level security;
create policy "venues public read" on public.venues
  for select to anon, authenticated using (is_active);

create table public.venue_claims (
  id uuid primary key default gen_random_uuid(),
  venue_id uuid not null references public.venues (id) on delete cascade,
  user_id uuid not null references public.profiles (id) on delete cascade,
  status text not null default 'pending' check (status in ('pending', 'approved', 'rejected')),
  evidence text,
  created_at timestamptz not null default now(),
  unique (venue_id, user_id)
);

alter table public.venue_claims enable row level security;
create policy "claims: own read" on public.venue_claims
  for select to authenticated using (user_id = auth.uid());
create policy "claims: own insert" on public.venue_claims
  for insert to authenticated with check (user_id = auth.uid() and status = 'pending');

-- does the current user manage this venue?
create or replace function public.manages_venue(p_venue uuid, p_user uuid)
returns boolean
language sql stable security definer set search_path = public
as $$
  select exists (
    select 1 from venue_claims
    where venue_id = p_venue and user_id = p_user and status = 'approved'
  ) or exists (
    select 1 from venues where id = p_venue and claimed_by = p_user
  );
$$;

-- nearest venues for the check-in picker
create or replace function public.venues_near(p_lat float8, p_lng float8, p_limit int default 30)
returns table (
  id uuid, slug text, name text, category text,
  lat float8, lng float8, has_terrace boolean, stadtteil_id int,
  distance_m float8
)
language sql stable
as $$
  select v.id, v.slug, v.name, v.category, v.lat, v.lng, v.has_terrace, v.stadtteil_id,
         st_distance(v.location, st_setsrid(st_makepoint(p_lng, p_lat), 4326)::geography)
  from public.venues v
  where v.is_active
  order by v.location <-> st_setsrid(st_makepoint(p_lng, p_lat), 4326)::geography
  limit p_limit;
$$;
