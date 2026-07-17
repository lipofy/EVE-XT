create table public.conversations (
  id uuid primary key default gen_random_uuid(),
  is_group boolean not null default false,
  title text,
  dm_key text unique, -- least(a,b)||':'||greatest(a,b) for 1:1, null for groups
  created_by uuid not null references public.profiles (id),
  created_at timestamptz not null default now()
);

create table public.conversation_members (
  conversation_id uuid not null references public.conversations (id) on delete cascade,
  user_id uuid not null references public.profiles (id) on delete cascade,
  joined_at timestamptz not null default now(),
  last_read_at timestamptz not null default now(),
  primary key (conversation_id, user_id)
);

create table public.messages (
  id uuid primary key default gen_random_uuid(),
  conversation_id uuid not null references public.conversations (id) on delete cascade,
  sender_id uuid not null references public.profiles (id) on delete cascade,
  body text check (char_length(body) <= 2000),
  image_path text,
  created_at timestamptz not null default now(),
  check (body is not null or image_path is not null)
);

create index messages_conv_idx on public.messages (conversation_id, created_at desc);
create index conv_members_user_idx on public.conversation_members (user_id);

create or replace function public.is_member(p_conv uuid, p_user uuid)
returns boolean
language sql stable security definer set search_path = public
as $$
  select exists (
    select 1 from conversation_members
    where conversation_id = p_conv and user_id = p_user
  );
$$;

alter table public.conversations enable row level security;
alter table public.conversation_members enable row level security;
alter table public.messages enable row level security;

create policy "conversations: members read" on public.conversations
  for select to authenticated using (public.is_member(id, auth.uid()));

create policy "members: members read" on public.conversation_members
  for select to authenticated using (public.is_member(conversation_id, auth.uid()));

create policy "members: own update" on public.conversation_members
  for update to authenticated
  using (user_id = auth.uid()) with check (user_id = auth.uid());

create policy "messages: members read" on public.messages
  for select to authenticated using (public.is_member(conversation_id, auth.uid()));

create policy "messages: members write" on public.messages
  for insert to authenticated
  with check (sender_id = auth.uid() and public.is_member(conversation_id, auth.uid()));

-- create-or-get a 1:1 conversation (only with friends)
create or replace function public.ensure_dm(p_other uuid)
returns uuid
language plpgsql security definer set search_path = public
as $$
declare
  v_key text;
  v_id uuid;
begin
  if p_other = auth.uid() then raise exception 'Kein Chat mit dir selbst'; end if;
  if not public.are_friends(auth.uid(), p_other) then
    raise exception 'Ihr seid noch keine Freunde';
  end if;
  v_key := least(auth.uid(), p_other)::text || ':' || greatest(auth.uid(), p_other)::text;
  select id into v_id from conversations where dm_key = v_key;
  if v_id is null then
    insert into conversations (is_group, dm_key, created_by)
    values (false, v_key, auth.uid())
    returning id into v_id;
    insert into conversation_members (conversation_id, user_id)
    values (v_id, auth.uid()), (v_id, p_other);
  end if;
  return v_id;
end;
$$;

-- group chat with friends
create or replace function public.create_group(p_title text, p_members uuid[])
returns uuid
language plpgsql security definer set search_path = public
as $$
declare
  v_id uuid;
  m uuid;
begin
  insert into conversations (is_group, title, created_by)
  values (true, coalesce(nullif(trim(p_title), ''), 'Stammtisch'), auth.uid())
  returning id into v_id;
  insert into conversation_members (conversation_id, user_id) values (v_id, auth.uid());
  foreach m in array p_members loop
    if public.are_friends(auth.uid(), m) then
      insert into conversation_members (conversation_id, user_id)
      values (v_id, m) on conflict do nothing;
    end if;
  end loop;
  return v_id;
end;
$$;
