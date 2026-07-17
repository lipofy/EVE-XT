"use client";

import { useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { supabaseBrowser } from "@/lib/supabase/client";
import { LargeTitle } from "@/components/ios/NavHeader";
import { SegmentedControl } from "@/components/ios/SegmentedControl";
import { EmptyState, Spinner } from "@/components/ios/misc";
import { FeedItem, type FeedCheckin } from "@/components/checkin/FeedItem";
import { Beer } from "lucide-react";

type Scope = "friends" | "city";

export default function FeedPage() {
  const supabase = supabaseBrowser();
  const qc = useQueryClient();
  const [scope, setScope] = useState<Scope>("friends");

  const { data: me } = useQuery({
    queryKey: ["me"],
    queryFn: async () => (await supabase.auth.getUser()).data.user,
  });

  const { data: friendIds } = useQuery({
    queryKey: ["friend-ids", me?.id],
    enabled: !!me,
    queryFn: async () => {
      const { data } = await supabase
        .from("friendships")
        .select("user_a,user_b")
        .eq("status", "accepted");
      return (data ?? []).map((f) => (f.user_a === me!.id ? f.user_b : f.user_a));
    },
  });

  const { data: checkins, isLoading } = useQuery({
    queryKey: ["feed", scope, me?.id, friendIds?.length],
    enabled: !!me && friendIds !== undefined,
    queryFn: async () => {
      let q = supabase
        .from("checkins")
        .select(
          "id,kind,note,photo_path,visibility,created_at,profiles(handle,display_name,avatar_config),venues(name,slug,category)"
        )
        .order("created_at", { ascending: false })
        .limit(60);
      if (scope === "friends") {
        q = q.in("user_id", [me!.id, ...(friendIds ?? [])]);
      } else {
        q = q.eq("visibility", "public");
      }
      const { data, error } = await q;
      if (error) throw error;
      return data as unknown as FeedCheckin[];
    },
  });

  // live updates
  useEffect(() => {
    const channel = supabase
      .channel("feed-live")
      .on(
        "postgres_changes",
        { event: "INSERT", schema: "public", table: "checkins" },
        () => qc.invalidateQueries({ queryKey: ["feed"] })
      )
      .subscribe();
    return () => {
      supabase.removeChannel(channel);
    };
  }, [supabase, qc]);

  return (
    <main>
      <div className="ios-material sticky top-0 z-30 safe-top">
        <LargeTitle sub="Was geht in München?">Feed</LargeTitle>
        <div className="px-4 pb-2.5">
          <SegmentedControl<Scope>
            options={[
              { value: "friends", label: "Freunde" },
              { value: "city", label: "Ganz München" },
            ]}
            value={scope}
            onChange={setScope}
          />
        </div>
      </div>

      <div className="space-y-3 px-4 pt-3">
        {isLoading && (
          <div className="flex justify-center py-16">
            <Spinner />
          </div>
        )}
        {!isLoading && !checkins?.length && (
          <EmptyState
            icon={<Beer size={44} strokeWidth={1.2} />}
            title={scope === "friends" ? "Noch nix los" : "Ganz München ist still"}
            text={
              scope === "friends"
                ? "Füge Freunde hinzu oder check selbst irgendwo ein – unten in der Mitte."
                : "Sei die erste Person, die heute öffentlich eincheckt!"
            }
          />
        )}
        {checkins?.map((c) => <FeedItem key={c.id} c={c} />)}
      </div>
    </main>
  );
}
