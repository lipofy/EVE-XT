create table public.profiles (
  id uuid primary key references auth.users (id) on delete cascade,
  handle citext unique check (handle ~ '^[a-z0-9_]{3,20}$'),
  display_name text,
  avatar_config jsonb not null default '{}'::jsonb,
  avatar_url text,
  xp int not null default 0 check (xp >= 0),
  level int generated always as (floor(sqrt(greatest(xp, 0) / 50.0))::int) stored,
  home_stadtteil text,
  is_venue_owner boolean not null default false,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create trigger profiles_updated_at
  before update on public.profiles
  for each row execute function moddatetime (updated_at);

-- auto-create profile on signup
create or replace function public.handle_new_user()
returns trigger
language plpgsql security definer set search_path = public
as $$
begin
  insert into public.profiles (id, display_name)
  values (new.id, split_part(coalesce(new.email, 'gast'), '@', 1))
  on conflict (id) do nothing;
  return new;
end;
$$;

create trigger on_auth_user_created
  after insert on auth.users
  for each row execute function public.handle_new_user();

-- API users must not write xp / owner flag directly (SECURITY DEFINER functions run
-- as table owner and are unaffected)
create or replace function public.protect_profile_cols()
returns trigger
language plpgsql
as $$
begin
  if current_user in ('authenticated', 'anon') then
    new.xp := old.xp;
    new.is_venue_owner := old.is_venue_owner;
  end if;
  return new;
end;
$$;

create trigger profiles_protect_cols
  before update on public.profiles
  for each row execute function public.protect_profile_cols();

alter table public.profiles enable row level security;

create policy "profiles readable by authenticated"
  on public.profiles for select to authenticated using (true);

create policy "own profile updatable"
  on public.profiles for update to authenticated
  using (id = auth.uid()) with check (id = auth.uid());
