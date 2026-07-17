create table public.reviews (
  id uuid primary key default gen_random_uuid(),
  venue_id uuid not null references public.venues (id) on delete cascade,
  user_id uuid not null references public.profiles (id) on delete cascade,
  stars smallint not null check (stars between 1 and 5),
  body text check (char_length(body) <= 1000),
  photo_path text,
  created_at timestamptz not null default now(),
  unique (venue_id, user_id)
);

create index reviews_venue_idx on public.reviews (venue_id, created_at desc);

alter table public.reviews enable row level security;
create policy "reviews public read" on public.reviews
  for select to anon, authenticated using (true);
create policy "reviews own write" on public.reviews
  for insert to authenticated with check (user_id = auth.uid());
create policy "reviews own update" on public.reviews
  for update to authenticated using (user_id = auth.uid());
create policy "reviews own delete" on public.reviews
  for delete to authenticated using (user_id = auth.uid());

-- official prices, maintained by the venue owner (B2B)
create table public.venue_prices (
  venue_id uuid not null references public.venues (id) on delete cascade,
  item text not null check (item in ('helles_05', 'aperol_spritz', 'radler_05', 'spezi')),
  price_cents int not null check (price_cents between 50 and 5000),
  updated_by uuid references public.profiles (id),
  updated_at timestamptz not null default now(),
  primary key (venue_id, item)
);

alter table public.venue_prices enable row level security;
create policy "prices public read" on public.venue_prices
  for select to anon, authenticated using (true);
create policy "prices owner write" on public.venue_prices
  for insert to authenticated with check (public.manages_venue(venue_id, auth.uid()));
create policy "prices owner update" on public.venue_prices
  for update to authenticated using (public.manages_venue(venue_id, auth.uid()));
create policy "prices owner delete" on public.venue_prices
  for delete to authenticated using (public.manages_venue(venue_id, auth.uid()));

-- crowd-sourced price reports with confirmations
create table public.price_reports (
  id uuid primary key default gen_random_uuid(),
  venue_id uuid not null references public.venues (id) on delete cascade,
  item text not null check (item in ('helles_05', 'aperol_spritz', 'radler_05', 'spezi')),
  price_cents int not null check (price_cents between 50 and 5000),
  reported_by uuid not null references public.profiles (id) on delete cascade,
  created_at timestamptz not null default now()
);

create index price_reports_venue_idx on public.price_reports (venue_id, item, created_at desc);

create table public.price_report_confirms (
  report_id uuid not null references public.price_reports (id) on delete cascade,
  user_id uuid not null references public.profiles (id) on delete cascade,
  created_at timestamptz not null default now(),
  primary key (report_id, user_id)
);

alter table public.price_reports enable row level security;
alter table public.price_report_confirms enable row level security;
create policy "reports public read" on public.price_reports
  for select to anon, authenticated using (true);
create policy "reports own insert" on public.price_reports
  for insert to authenticated with check (reported_by = auth.uid());
create policy "confirms public read" on public.price_report_confirms
  for select to anon, authenticated using (true);
create policy "confirms own insert" on public.price_report_confirms
  for insert to authenticated with check (user_id = auth.uid());

-- best known price per venue+item: official beats crowd, crowd ranked by confirmations
create view public.venue_best_prices
with (security_invoker = on) as
select distinct on (venue_id, item)
  venue_id, item, price_cents, source, confirmations
from (
  select venue_id, item, price_cents, 'official' as source,
         0 as priority, 0 as confirmations, updated_at as ts
  from public.venue_prices
  union all
  select pr.venue_id, pr.item, pr.price_cents, 'crowd',
         1,
         coalesce((select count(*)::int from public.price_report_confirms c where c.report_id = pr.id), 0),
         pr.created_at
  from public.price_reports pr
  where pr.created_at > now() - interval '90 days'
) u
order by venue_id, item, priority, confirmations desc, ts desc;

-- promos / "Lockangebote"
create table public.promos (
  id uuid primary key default gen_random_uuid(),
  venue_id uuid not null references public.venues (id) on delete cascade,
  title text not null,
  description text,
  item text check (item in ('helles_05', 'aperol_spritz', 'radler_05', 'spezi')),
  promo_price_cents int check (promo_price_cents between 50 and 5000),
  days_of_week smallint[] not null default '{1,2,3,4,5,6,7}', -- ISO: 1=Mo
  start_time time not null default '16:00',
  end_time time not null default '19:00',
  valid_from date,
  valid_until date,
  is_active boolean not null default true,
  created_by uuid references public.profiles (id),
  created_at timestamptz not null default now()
);

create index promos_venue_idx on public.promos (venue_id);

alter table public.promos enable row level security;
create policy "promos public read" on public.promos
  for select to anon, authenticated using (is_active);
create policy "promos owner write" on public.promos
  for insert to authenticated with check (public.manages_venue(venue_id, auth.uid()));
create policy "promos owner update" on public.promos
  for update to authenticated using (public.manages_venue(venue_id, auth.uid()));
create policy "promos owner delete" on public.promos
  for delete to authenticated using (public.manages_venue(venue_id, auth.uid()));

create view public.promos_live_now
with (security_invoker = on) as
select p.*
from public.promos p
where p.is_active
  and (p.valid_from is null or p.valid_from <= (now() at time zone 'Europe/Berlin')::date)
  and (p.valid_until is null or p.valid_until >= (now() at time zone 'Europe/Berlin')::date)
  and extract(isodow from now() at time zone 'Europe/Berlin')::smallint = any (p.days_of_week)
  and (now() at time zone 'Europe/Berlin')::time between p.start_time and p.end_time;
