create table public.checkins (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references public.profiles (id) on delete cascade,
  venue_id uuid not null references public.venues (id) on delete cascade,
  kind text not null default 'beer' check (kind in ('beer', 'aperol', 'food', 'water', 'other')),
  note text check (char_length(note) <= 280),
  photo_path text,
  visibility text not null default 'friends' check (visibility in ('friends', 'public')),
  created_at timestamptz not null default now()
);

create index checkins_venue_idx on public.checkins (venue_id, created_at desc);
create index checkins_user_idx on public.checkins (user_id, created_at desc);

-- max 1 check-in per venue per 20 minutes (water is exempt: "Zwischen-Wasser")
create or replace function public.checkin_rate_limit()
returns trigger
language plpgsql
as $$
begin
  if new.kind <> 'water' and exists (
    select 1 from public.checkins
    where user_id = new.user_id and venue_id = new.venue_id
      and kind <> 'water'
      and created_at > now() - interval '20 minutes'
  ) then
    raise exception 'Du bist hier gerade schon eingecheckt. Prost! (max. 1x je 20 Min.)';
  end if;
  return new;
end;
$$;

create trigger checkins_rate_limit
  before insert on public.checkins
  for each row execute function public.checkin_rate_limit();

alter table public.checkins enable row level security;

create policy "checkins: own insert" on public.checkins
  for insert to authenticated with check (user_id = auth.uid());

create policy "checkins: visible" on public.checkins
  for select to authenticated
  using (
    user_id = auth.uid()
    or visibility = 'public'
    or public.are_friends(auth.uid(), user_id)
  );

create policy "checkins: own delete" on public.checkins
  for delete to authenticated using (user_id = auth.uid());

-- "Wo ist gerade viel los?" — aggregates only, never identities
create or replace function public.get_busy_venues()
returns table (venue_id uuid, checkins_2h bigint, people_2h bigint)
language sql stable security definer set search_path = public
as $$
  select venue_id, count(*), count(distinct user_id)
  from checkins
  where created_at > now() - interval '2 hours'
  group by venue_id;
$$;

-- "Wo sind meine Freunde gerade?"
create or replace function public.get_friends_now()
returns table (
  user_id uuid, handle citext, display_name text, avatar_config jsonb,
  venue_id uuid, venue_name text, venue_slug text, lat float8, lng float8,
  kind text, created_at timestamptz
)
language sql stable security definer set search_path = public
as $$
  select distinct on (c.user_id)
    c.user_id, p.handle, p.display_name, p.avatar_config,
    v.id, v.name, v.slug, v.lat, v.lng, c.kind, c.created_at
  from checkins c
  join profiles p on p.id = c.user_id
  join venues v on v.id = c.venue_id
  where c.created_at > now() - interval '2 hours'
    and c.user_id <> auth.uid()
    and public.are_friends(auth.uid(), c.user_id)
  order by c.user_id, c.created_at desc;
$$;
