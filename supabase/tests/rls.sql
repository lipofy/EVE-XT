-- RLS smoke tests — run against a seeded demo DB:
--   docker exec -i supabase_db_EVE-XT psql -U postgres -d postgres -v ON_ERROR_STOP=1 < supabase/tests/rls.sql
-- Each block raises an exception (failing the script) when a rule is violated.

begin;

-- fixture: vroni posts a friends-only check-in
with v as (select id from profiles where handle = 'vroni'),
     ven as (select id from venues limit 1)
insert into checkins (user_id, venue_id, kind, visibility)
select v.id, ven.id, 'beer', 'friends' from v, ven;

-- 1) resi (NOT friends with vroni) must not see vroni's friends-only check-in
do $$
declare
  resi uuid;
  vroni uuid;
  n int;
begin
  select id into resi from profiles where handle = 'resi';
  select id into vroni from profiles where handle = 'vroni';

  execute format('set local request.jwt.claims = %L',
    json_build_object('sub', resi, 'role', 'authenticated')::text);
  set local role authenticated;

  select count(*) into n from checkins
    where user_id = vroni and visibility = 'friends';
  if n > 0 then
    raise exception 'RLS-LECK: resi sieht friends-only Check-ins von vroni (%)', n;
  end if;

  reset role;
end $$;

-- 2) maxi (friends with vroni) DOES see it
do $$
declare
  maxi uuid;
  vroni uuid;
  n int;
begin
  select id into maxi from profiles where handle = 'maxi';
  select id into vroni from profiles where handle = 'vroni';

  execute format('set local request.jwt.claims = %L',
    json_build_object('sub', maxi, 'role', 'authenticated')::text);
  set local role authenticated;

  select count(*) into n from checkins
    where user_id = vroni and visibility = 'friends';
  if n = 0 then
    raise exception 'FEHLER: maxi (Freund) sieht friends-only Check-in von vroni nicht';
  end if;

  reset role;
end $$;

-- 3) resi (not a member) must not read maxi↔vroni messages
do $$
declare
  resi uuid;
  n int;
begin
  select id into resi from profiles where handle = 'resi';

  execute format('set local request.jwt.claims = %L',
    json_build_object('sub', resi, 'role', 'authenticated')::text);
  set local role authenticated;

  select count(*) into n from messages;
  if n > 0 then
    raise exception 'RLS-LECK: resi liest % fremde Nachrichten', n;
  end if;

  reset role;
end $$;

-- 4) basti (no approved claim) must not write official venue prices
do $$
declare
  basti uuid;
  ven uuid;
begin
  select id into basti from profiles where handle = 'basti';
  select venue_id into ven from venue_claims where status = 'approved' limit 1;

  execute format('set local request.jwt.claims = %L',
    json_build_object('sub', basti, 'role', 'authenticated')::text);
  set local role authenticated;

  begin
    insert into venue_prices (venue_id, item, price_cents, updated_by)
    values (ven, 'helles_05', 100, basti);
    raise exception 'RLS-LECK: basti darf offizielle Preise schreiben';
  exception
    when insufficient_privilege then null; -- expected
    when others then
      if sqlerrm like 'RLS-LECK%' then raise; end if;
      null; -- new row violates row-level security → also fine
  end;

  reset role;
end $$;

-- 5) maxi (approved owner) CAN write prices for his venue
do $$
declare
  maxi uuid;
  ven uuid;
begin
  select id into maxi from profiles where handle = 'maxi';
  select venue_id into ven from venue_claims
    where status = 'approved' and user_id = maxi limit 1;

  execute format('set local request.jwt.claims = %L',
    json_build_object('sub', maxi, 'role', 'authenticated')::text);
  set local role authenticated;

  insert into venue_prices (venue_id, item, price_cents, updated_by)
  values (ven, 'spezi', 420, maxi)
  on conflict (venue_id, item) do update set price_cents = 420;

  reset role;
end $$;

-- 6) direct XP manipulation by a user must be neutralized
do $$
declare
  maxi uuid;
  xp_before int;
  xp_after int;
begin
  select id into maxi from profiles where handle = 'maxi';
  select xp into xp_before from profiles where id = maxi;

  execute format('set local request.jwt.claims = %L',
    json_build_object('sub', maxi, 'role', 'authenticated')::text);
  set local role authenticated;

  update profiles set xp = 999999 where id = maxi;

  reset role;
  select xp into xp_after from profiles where id = maxi;
  if xp_after <> xp_before then
    raise exception 'RLS-LECK: XP direkt manipulierbar (% → %)', xp_before, xp_after;
  end if;
end $$;

rollback; -- tests leave no traces

select 'RLS-Tests: alle bestanden ✅' as result;
