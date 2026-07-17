"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { supabaseBrowser } from "@/lib/supabase/client";
import { LargeTitle } from "@/components/ios/NavHeader";
import { EmptyState } from "@/components/ios/misc";
import { Avatar, type AvatarConfig } from "@/components/social/Avatar";
import { timeAgo } from "@/lib/format";
import { MessagesSquare, Users } from "lucide-react";

export default function ChatListPage() {
  const supabase = supabaseBrowser();

  const { data: me } = useQuery({
    queryKey: ["me"],
    queryFn: async () => (await supabase.auth.getUser()).data.user,
  });

  const { data: conversations, isLoading } = useQuery({
    queryKey: ["conversations", me?.id],
    enabled: !!me,
    refetchInterval: 30_000,
    queryFn: async () => {
      const { data: convs } = await supabase
        .from("conversations")
        .select(
          "id,is_group,title,conversation_members(user_id,last_read_at,profiles(handle,display_name,avatar_config))"
        );
      if (!convs?.length) return [];

      const results = await Promise.all(
        convs.map(async (c) => {
          const { data: last } = await supabase
            .from("messages")
            .select("body,image_path,created_at,sender_id")
            .eq("conversation_id", c.id)
            .order("created_at", { ascending: false })
            .limit(1)
            .maybeSingle();
          const myMembership = c.conversation_members.find(
            (m) => m.user_id === me!.id
          );
          const { count: unread } = await supabase
            .from("messages")
            .select("id", { count: "exact", head: true })
            .eq("conversation_id", c.id)
            .neq("sender_id", me!.id)
            .gt("created_at", myMembership?.last_read_at ?? "1970-01-01");
          return { ...c, last, unread: unread ?? 0 };
        })
      );
      return results.sort(
        (a, b) =>
          new Date(b.last?.created_at ?? 0).getTime() -
          new Date(a.last?.created_at ?? 0).getTime()
      );
    },
  });

  return (
    <main>
      <div className="ios-material sticky top-0 z-30 safe-top">
        <LargeTitle sub="Deine Stammtische">Chats</LargeTitle>
      </div>

      <div className="px-4 pt-2">
        {!isLoading && !conversations?.length && (
          <EmptyState
            icon={<MessagesSquare size={44} strokeWidth={1.2} />}
            title="Noch keine Chats"
            text="Öffne einen Chat über deine Freundesliste."
          />
        )}
        <div className="overflow-hidden rounded-2xl bg-bg-elevated [&>*+*]:border-t [&>*+*]:border-separator/50">
          {conversations?.map((c) => {
            const others = c.conversation_members.filter(
              (m) => m.user_id !== me?.id
            );
            const first = others[0]?.profiles;
            const title = c.is_group
              ? c.title || "Stammtisch"
              : first?.display_name || first?.handle || "Chat";
            const preview = c.last?.image_path
              ? "📷 Foto"
              : (c.last?.body ?? "Sag Servus!");
            return (
              <Link
                key={c.id}
                href={`/chat/${c.id}`}
                className="pressable flex items-center gap-3 px-4 py-3"
              >
                {c.is_group ? (
                  <span className="flex size-11 items-center justify-center rounded-full bg-fill-2">
                    <Users size={22} className="text-label-2" />
                  </span>
                ) : (
                  <Avatar
                    config={first?.avatar_config as AvatarConfig}
                    seed={first?.handle ?? "?"}
                    size={44}
                  />
                )}
                <div className="min-w-0 flex-1">
                  <div className="flex items-baseline justify-between gap-2">
                    <p className="truncate text-[16px] font-semibold">{title}</p>
                    {c.last && (
                      <span className="shrink-0 text-[12px] text-label-3">
                        {timeAgo(c.last.created_at)}
                      </span>
                    )}
                  </div>
                  <p className="truncate text-[14px] text-label-2">{preview}</p>
                </div>
                {c.unread > 0 && (
                  <span className="flex size-5 items-center justify-center rounded-full bg-tint text-[11px] font-bold text-white">
                    {c.unread > 9 ? "9+" : c.unread}
                  </span>
                )}
              </Link>
            );
          })}
        </div>
      </div>
    </main>
  );
}
