create table public.friendships (
  user_a uuid not null references public.profiles (id) on delete cascade,
  user_b uuid not null references public.profiles (id) on delete cascade,
  requested_by uuid not null references public.profiles (id),
  status text not null default 'pending' check (status in ('pending', 'accepted', 'declined', 'blocked')),
  created_at timestamptz not null default now(),
  responded_at timestamptz,
  primary key (user_a, user_b),
  check (user_a < user_b),
  check (requested_by in (user_a, user_b))
);

create index friendships_b_idx on public.friendships (user_b);

create or replace function public.are_friends(p_x uuid, p_y uuid)
returns boolean
language sql stable security definer set search_path = public
as $$
  select exists (
    select 1 from friendships
    where user_a = least(p_x, p_y) and user_b = greatest(p_x, p_y)
      and status = 'accepted'
  );
$$;

alter table public.friendships enable row level security;

create policy "friendships: participants read" on public.friendships
  for select to authenticated using (auth.uid() in (user_a, user_b));

create policy "friendships: request" on public.friendships
  for insert to authenticated
  with check (requested_by = auth.uid() and auth.uid() in (user_a, user_b) and status = 'pending');

-- only the recipient may answer; requester may cancel via delete
create policy "friendships: respond" on public.friendships
  for update to authenticated
  using (auth.uid() in (user_a, user_b) and auth.uid() <> requested_by and status = 'pending')
  with check (status in ('accepted', 'declined', 'blocked'));

create policy "friendships: withdraw/unfriend" on public.friendships
  for delete to authenticated using (auth.uid() in (user_a, user_b));

-- convenience RPC: send request by handle
create or replace function public.request_friend(p_handle citext)
returns void
language plpgsql security definer set search_path = public
as $$
declare
  target uuid;
begin
  select id into target from profiles where handle = p_handle;
  if target is null then raise exception 'Unbekannter Spitzname'; end if;
  if target = auth.uid() then raise exception 'Das bist du selbst'; end if;
  insert into friendships (user_a, user_b, requested_by)
  values (least(auth.uid(), target), greatest(auth.uid(), target), auth.uid())
  on conflict (user_a, user_b) do nothing;
end;
$$;
