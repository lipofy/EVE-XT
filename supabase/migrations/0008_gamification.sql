create table public.badges (
  id text primary key,
  name_de text not null,
  description_de text not null,
  icon text not null, -- emoji for v1; brand artwork later
  xp_reward int not null default 25,
  tier smallint not null default 1
);

alter table public.badges enable row level security;
create policy "badges public read" on public.badges
  for select to anon, authenticated using (true);

create table public.user_badges (
  user_id uuid not null references public.profiles (id) on delete cascade,
  badge_id text not null references public.badges (id) on delete cascade,
  awarded_at timestamptz not null default now(),
  primary key (user_id, badge_id)
);

alter table public.user_badges enable row level security;
create policy "user_badges readable" on public.user_badges
  for select to authenticated using (true);
-- inserts only via SECURITY DEFINER award function

create table public.xp_events (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references public.profiles (id) on delete cascade,
  amount int not null,
  reason text not null,
  ref_id uuid,
  created_at timestamptz not null default now()
);

create index xp_events_user_idx on public.xp_events (user_id, created_at desc);

alter table public.xp_events enable row level security;
create policy "xp_events own read" on public.xp_events
  for select to authenticated using (user_id = auth.uid());

create table public.streaks (
  user_id uuid primary key references public.profiles (id) on delete cascade,
  current_days int not null default 0,
  longest_days int not null default 0,
  last_checkin_date date
);

alter table public.streaks enable row level security;
create policy "streaks readable" on public.streaks
  for select to authenticated using (true);

-- ---------------------------------------------------------------------------

create or replace function public.grant_xp(p_user uuid, p_amount int, p_reason text, p_ref uuid default null)
returns void
language plpgsql security definer set search_path = public
as $$
begin
  insert into xp_events (user_id, amount, reason, ref_id)
  values (p_user, p_amount, p_reason, p_ref);
  update profiles set xp = greatest(0, xp + p_amount) where id = p_user;
end;
$$;

create or replace function public.award_badge(p_user uuid, p_badge text)
returns void
language plpgsql security definer set search_path = public
as $$
begin
  insert into user_badges (user_id, badge_id)
  values (p_user, p_badge)
  on conflict do nothing;
  if found then
    perform public.grant_xp(p_user, (select xp_reward from badges where id = p_badge), 'badge:' || p_badge);
  end if;
end;
$$;

-- the badge/XP engine: runs transactionally on every check-in
create or replace function public.process_checkin()
returns trigger
language plpgsql security definer set search_path = public
as $$
declare
  v_local_date date := (new.created_at at time zone 'Europe/Berlin')::date;
  v_local_time time := (new.created_at at time zone 'Europe/Berlin')::time;
  v_streak record;
  n_total int;
  n_venues int;
  n_stadtteile int;
  n_biergarten int;
  n_water int;
  n_terrace_sun int;
  v_category text;
begin
  -- base XP
  perform public.grant_xp(
    new.user_id,
    case when new.kind = 'water' then 5 else 10 end
      + case when new.photo_path is not null then 5 else 0 end,
    'checkin:' || new.kind,
    new.id
  );

  -- streak upkeep (Europe/Berlin days)
  insert into streaks (user_id, current_days, longest_days, last_checkin_date)
  values (new.user_id, 1, 1, v_local_date)
  on conflict (user_id) do update set
    current_days = case
      when streaks.last_checkin_date = excluded.last_checkin_date then streaks.current_days
      when streaks.last_checkin_date = excluded.last_checkin_date - 1 then streaks.current_days + 1
      else 1
    end,
    last_checkin_date = excluded.last_checkin_date;
  update streaks set longest_days = greatest(longest_days, current_days)
  where user_id = new.user_id
  returning * into v_streak;

  -- counters
  select count(*) into n_total from checkins where user_id = new.user_id;
  select count(distinct venue_id) into n_venues from checkins where user_id = new.user_id;
  select count(distinct v.stadtteil_id) into n_stadtteile
    from checkins c join venues v on v.id = c.venue_id
    where c.user_id = new.user_id and v.stadtteil_id is not null;
  select count(distinct c.venue_id) into n_biergarten
    from checkins c join venues v on v.id = c.venue_id
    where c.user_id = new.user_id and v.category = 'biergarten';
  select category into v_category from venues where id = new.venue_id;

  -- badge rules
  if n_total >= 1 then perform award_badge(new.user_id, 'first_checkin'); end if;
  if n_total >= 10 then perform award_badge(new.user_id, 'checkins_10'); end if;
  if n_total >= 50 then perform award_badge(new.user_id, 'checkins_50'); end if;
  if n_total >= 100 then perform award_badge(new.user_id, 'checkins_100'); end if;

  if n_venues >= 5 then perform award_badge(new.user_id, 'venues_5'); end if;
  if n_venues >= 10 then perform award_badge(new.user_id, 'venues_10'); end if;
  if n_venues >= 25 then perform award_badge(new.user_id, 'venues_25'); end if;

  if n_stadtteile >= 3 then perform award_badge(new.user_id, 'stadtteile_3'); end if;
  if n_stadtteile >= 5 then perform award_badge(new.user_id, 'stadtteile_5'); end if;
  if n_stadtteile >= 10 then perform award_badge(new.user_id, 'stadtteile_10'); end if;

  if n_biergarten >= 1 then perform award_badge(new.user_id, 'biergarten_1'); end if;
  if n_biergarten >= 5 then perform award_badge(new.user_id, 'biergarten_5'); end if;

  if v_streak.current_days >= 3 then perform award_badge(new.user_id, 'streak_3'); end if;
  if v_streak.current_days >= 7 then perform award_badge(new.user_id, 'streak_7'); end if;

  -- "Zwischen-Wasser": a water check-in within 90 min of a beer at the same venue
  if new.kind = 'water' and exists (
    select 1 from checkins
    where user_id = new.user_id and venue_id = new.venue_id and kind = 'beer'
      and created_at > new.created_at - interval '90 minutes'
      and created_at < new.created_at
  ) then
    perform award_badge(new.user_id, 'hydro_homie');
    select count(*) into n_water from checkins
      where user_id = new.user_id and kind = 'water';
    if n_water >= 10 then perform award_badge(new.user_id, 'hydro_pro'); end if;
  end if;

  if new.kind = 'aperol' then perform award_badge(new.user_id, 'aperol_o_clock'); end if;
  if v_local_time < '12:00' then perform award_badge(new.user_id, 'early_bird'); end if;
  if v_local_time >= '23:00' then perform award_badge(new.user_id, 'night_owl'); end if;

  -- sunseeker: 5 afternoon check-ins at terrace venues
  select count(*) into n_terrace_sun
    from checkins c join venues v on v.id = c.venue_id
    where c.user_id = new.user_id and v.has_terrace
      and (c.created_at at time zone 'Europe/Berlin')::time between '14:00' and '18:00';
  if n_terrace_sun >= 5 then perform award_badge(new.user_id, 'sunseeker'); end if;

  return new;
end;
$$;

create trigger checkins_process
  after insert on public.checkins
  for each row execute function public.process_checkin();

-- review + friendship badges
create or replace function public.process_review()
returns trigger
language plpgsql security definer set search_path = public
as $$
declare n int;
begin
  perform public.grant_xp(new.user_id, 15, 'review', new.id);
  select count(*) into n from reviews where user_id = new.user_id;
  if n >= 1 then perform award_badge(new.user_id, 'critic_1'); end if;
  if n >= 5 then perform award_badge(new.user_id, 'critic_5'); end if;
  return new;
end;
$$;

create trigger reviews_process
  after insert on public.reviews
  for each row execute function public.process_review();

create or replace function public.process_friendship()
returns trigger
language plpgsql security definer set search_path = public
as $$
declare n_a int; n_b int;
begin
  if new.status = 'accepted' and old.status = 'pending' then
    select count(*) into n_a from friendships where (user_a = new.user_a or user_b = new.user_a) and status = 'accepted';
    select count(*) into n_b from friendships where (user_a = new.user_b or user_b = new.user_b) and status = 'accepted';
    if n_a >= 1 then perform award_badge(new.user_a, 'first_friend'); end if;
    if n_b >= 1 then perform award_badge(new.user_b, 'first_friend'); end if;
    if n_a >= 5 then perform award_badge(new.user_a, 'social_butterfly'); end if;
    if n_b >= 5 then perform award_badge(new.user_b, 'social_butterfly'); end if;
  end if;
  return new;
end;
$$;

create trigger friendships_process
  after update on public.friendships
  for each row execute function public.process_friendship();

-- nightly streak close-out (no-op where pg_cron is missing)
do $$ begin
  perform cron.schedule(
    'close-streaks', '5 3 * * *',
    $cron$update public.streaks set current_days = 0
      where last_checkin_date < (now() at time zone 'Europe/Berlin')::date - 1$cron$
  );
exception when others then
  raise notice 'pg_cron not available, skipping schedule';
end $$;
