-- Storage buckets
insert into storage.buckets (id, name, public)
values
  ('avatars', 'avatars', true),
  ('checkin-photos', 'checkin-photos', true),
  ('review-photos', 'review-photos', true),
  ('chat-images', 'chat-images', false)
on conflict (id) do nothing;

-- public buckets: anyone may read, users write only inside their own folder {uid}/...
create policy "public buckets read" on storage.objects
  for select to anon, authenticated
  using (bucket_id in ('avatars', 'checkin-photos', 'review-photos'));

create policy "own folder write" on storage.objects
  for insert to authenticated
  with check (
    bucket_id in ('avatars', 'checkin-photos', 'review-photos')
    and (storage.foldername(name))[1] = auth.uid()::text
  );

create policy "own folder update" on storage.objects
  for update to authenticated
  using (
    bucket_id in ('avatars', 'checkin-photos', 'review-photos')
    and (storage.foldername(name))[1] = auth.uid()::text
  );

create policy "own folder delete" on storage.objects
  for delete to authenticated
  using (
    bucket_id in ('avatars', 'checkin-photos', 'review-photos', 'chat-images')
    and owner_id::uuid = auth.uid()
  );

-- chat images: path {conversationId}/{filename}; members only
create policy "chat images read" on storage.objects
  for select to authenticated
  using (
    bucket_id = 'chat-images'
    and public.is_member(((storage.foldername(name))[1])::uuid, auth.uid())
  );

create policy "chat images write" on storage.objects
  for insert to authenticated
  with check (
    bucket_id = 'chat-images'
    and public.is_member(((storage.foldername(name))[1])::uuid, auth.uid())
  );

-- Realtime: chat, live feed, badge toasts (RLS applies to subscribers)
alter publication supabase_realtime add table public.messages;
alter publication supabase_realtime add table public.checkins;
alter publication supabase_realtime add table public.user_badges;
