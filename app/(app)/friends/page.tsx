"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { supabaseBrowser } from "@/lib/supabase/client";
import { NavHeader, LargeTitle } from "@/components/ios/NavHeader";
import { Input } from "@/components/ios/Input";
import { EmptyState, Pill } from "@/components/ios/misc";
import { Avatar, type AvatarConfig } from "@/components/social/Avatar";
import { KIND_META, timeAgo } from "@/lib/format";
import { Check, MapPin, MessageCircle, UserPlus, Users, X } from "lucide-react";

type ProfileLite = {
  id: string;
  handle: string;
  display_name: string | null;
  avatar_config: AvatarConfig | null;
};

export default function FriendsPage() {
  const supabase = supabaseBrowser();
  const qc = useQueryClient();
  const router = useRouter();
  const [search, setSearch] = useState("");
  const [feedback, setFeedback] = useState<string | null>(null);

  const { data: me } = useQuery({
    queryKey: ["me"],
    queryFn: async () => (await supabase.auth.getUser()).data.user,
  });

  const { data: friendships } = useQuery({
    queryKey: ["friendships", me?.id],
    enabled: !!me,
    queryFn: async () => {
      const { data } = await supabase
        .from("friendships")
        .select(
          "user_a,user_b,requested_by,status,created_at,a:profiles!friendships_user_a_fkey(id,handle,display_name,avatar_config),b:profiles!friendships_user_b_fkey(id,handle,display_name,avatar_config)"
        )
        .in("status", ["pending", "accepted"]);
      return data ?? [];
    },
  });

  const { data: friendsNow } = useQuery({
    queryKey: ["friends-now"],
    refetchInterval: 60_000,
    queryFn: async () => {
      const { data } = await supabase.rpc("get_friends_now");
      return data ?? [];
    },
  });

  const { data: found } = useQuery({
    queryKey: ["user-search", search],
    enabled: search.length >= 2,
    queryFn: async () => {
      const { data } = await supabase
        .from("profiles")
        .select("id,handle,display_name,avatar_config")
        .ilike("handle", `%${search}%`)
        .limit(10);
      return (data ?? []) as ProfileLite[];
    },
  });

  if (!me) return null;

  const other = (f: NonNullable<typeof friendships>[number]) =>
    (f.user_a === me.id ? f.b : f.a) as unknown as ProfileLite;

  const incoming = friendships?.filter(
    (f) => f.status === "pending" && f.requested_by !== me.id
  );
  const outgoing = friendships?.filter(
    (f) => f.status === "pending" && f.requested_by === me.id
  );
  const accepted = friendships?.filter((f) => f.status === "accepted");
  const relatedIds = new Set(
    (friendships ?? []).flatMap((f) => [f.user_a, f.user_b])
  );

  async function sendRequest(handle: string) {
    setFeedback(null);
    const { error } = await supabase.rpc("request_friend", { p_handle: handle });
    setFeedback(error ? error.message : `Anfrage an ${handle} gesendet 🍻`);
    qc.invalidateQueries({ queryKey: ["friendships"] });
    setSearch("");
  }

  async function respond(f: NonNullable<typeof friendships>[number], accept: boolean) {
    await supabase
      .from("friendships")
      .update({
        status: accept ? "accepted" : "declined",
        responded_at: new Date().toISOString(),
      })
      .eq("user_a", f.user_a)
      .eq("user_b", f.user_b);
    qc.invalidateQueries({ queryKey: ["friendships"] });
  }

  async function openChat(otherId: string) {
    const { data } = await supabase.rpc("ensure_dm", { p_other: otherId });
    if (data) router.push(`/chat/${data}`);
  }

  return (
    <main>
      <NavHeader back="/profile" title="Freunde" />
      <LargeTitle sub="Wer ist gerade wo?">Freunde</LargeTitle>

      <div className="space-y-5 px-4">
        <div>
          <Input
            placeholder="Spitznamen suchen…"
            value={search}
            autoCapitalize="none"
            onChange={(e) => setSearch(e.target.value.toLowerCase())}
          />
          {feedback && (
            <p className="mt-2 text-[13px] text-label-2">{feedback}</p>
          )}
          {!!found?.length && (
            <div className="mt-2 overflow-hidden rounded-2xl bg-bg-elevated [&>*+*]:border-t [&>*+*]:border-separator/50">
              {found
                .filter((p) => p.id !== me.id)
                .map((p) => (
                  <div key={p.id} className="flex items-center gap-3 px-4 py-2.5">
                    <Avatar config={p.avatar_config} seed={p.handle} size={36} />
                    <div className="min-w-0 flex-1">
                      <p className="text-[15px] font-medium">
                        {p.display_name || p.handle}
                      </p>
                      <p className="text-[13px] text-label-2">@{p.handle}</p>
                    </div>
                    {relatedIds.has(p.id) ? (
                      <Pill>schon verbunden</Pill>
                    ) : (
                      <button
                        onClick={() => sendRequest(p.handle)}
                        className="pressable rounded-full bg-tint/12 p-2 text-tint"
                        aria-label="Anfrage senden"
                      >
                        <UserPlus size={18} />
                      </button>
                    )}
                  </div>
                ))}
            </div>
          )}
        </div>

        {!!friendsNow?.length && (
          <div>
            <p className="mb-2 text-[13px] uppercase tracking-wide text-label-2">
              Gerade unterwegs 🔥
            </p>
            <div className="overflow-hidden rounded-2xl bg-bg-elevated [&>*+*]:border-t [&>*+*]:border-separator/50">
              {friendsNow.map((f) => (
                <Link
                  key={f.user_id}
                  href={`/venue/${f.venue_slug}`}
                  className="pressable flex items-center gap-3 px-4 py-2.5"
                >
                  <Avatar
                    config={f.avatar_config as AvatarConfig}
                    seed={f.handle}
                    size={40}
                  />
                  <div className="min-w-0 flex-1">
                    <p className="text-[15px] font-medium">
                      {f.display_name || f.handle}{" "}
                      <span className="text-label-2">
                        {KIND_META[f.kind]?.emoji}
                      </span>
                    </p>
                    <p className="flex items-center gap-1 text-[13px] text-tint">
                      <MapPin size={12} /> {f.venue_name} ·{" "}
                      {timeAgo(f.created_at)}
                    </p>
                  </div>
                </Link>
              ))}
            </div>
          </div>
        )}

        {!!incoming?.length && (
          <div>
            <p className="mb-2 text-[13px] uppercase tracking-wide text-label-2">
              Anfragen
            </p>
            <div className="overflow-hidden rounded-2xl bg-bg-elevated [&>*+*]:border-t [&>*+*]:border-separator/50">
              {incoming.map((f) => {
                const p = other(f);
                return (
                  <div
                    key={p.id}
                    className="flex items-center gap-3 px-4 py-2.5"
                  >
                    <Avatar config={p.avatar_config} seed={p.handle} size={36} />
                    <div className="min-w-0 flex-1">
                      <p className="text-[15px] font-medium">
                        {p.display_name || p.handle}
                      </p>
                      <p className="text-[13px] text-label-2">@{p.handle}</p>
                    </div>
                    <button
                      onClick={() => respond(f, true)}
                      className="pressable rounded-full bg-green/15 p-2 text-green"
                      aria-label="Annehmen"
                    >
                      <Check size={18} />
                    </button>
                    <button
                      onClick={() => respond(f, false)}
                      className="pressable rounded-full bg-red/12 p-2 text-red"
                      aria-label="Ablehnen"
                    >
                      <X size={18} />
                    </button>
                  </div>
                );
              })}
            </div>
          </div>
        )}

        <div>
          <p className="mb-2 text-[13px] uppercase tracking-wide text-label-2">
            Alle Freunde ({accepted?.length ?? 0})
          </p>
          {!accepted?.length ? (
            <EmptyState
              icon={<Users size={40} strokeWidth={1.2} />}
              title="Noch keine Freunde"
              text="Such oben nach Spitznamen und schick eine Anfrage."
            />
          ) : (
            <div className="overflow-hidden rounded-2xl bg-bg-elevated [&>*+*]:border-t [&>*+*]:border-separator/50">
              {accepted.map((f) => {
                const p = other(f);
                return (
                  <div key={p.id} className="flex items-center gap-3 px-4 py-2.5">
                    <Link href={`/profile/${p.handle}`} className="flex min-w-0 flex-1 items-center gap-3">
                      <Avatar config={p.avatar_config} seed={p.handle} size={36} />
                      <span className="min-w-0">
                        <span className="block truncate text-[15px] font-medium">
                          {p.display_name || p.handle}
                        </span>
                        <span className="text-[13px] text-label-2">@{p.handle}</span>
                      </span>
                    </Link>
                    <button
                      onClick={() => openChat(p.id)}
                      className="pressable rounded-full bg-tint/12 p-2 text-tint"
                      aria-label="Chat öffnen"
                    >
                      <MessageCircle size={18} />
                    </button>
                  </div>
                );
              })}
            </div>
          )}
        </div>

        {!!outgoing?.length && (
          <p className="pb-4 text-[13px] text-label-2">
            Ausstehend:{" "}
            {outgoing.map((f) => "@" + other(f).handle).join(", ")}
          </p>
        )}
      </div>
    </main>
  );
}
