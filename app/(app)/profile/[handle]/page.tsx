import { notFound } from "next/navigation";
import { supabaseServer } from "@/lib/supabase/server";
import { NavHeader } from "@/components/ios/NavHeader";
import { XPBar } from "@/components/gamification/XPBar";
import { BadgeGrid, type BadgeInfo } from "@/components/gamification/BadgeGrid";
import { ProfileActions } from "./profile-actions";
import { ProfileHeader } from "../profile-client";

export default async function OtherProfilePage({
  params,
}: {
  params: Promise<{ handle: string }>;
}) {
  const { handle } = await params;
  const supabase = await supabaseServer();
  const {
    data: { user },
  } = await supabase.auth.getUser();

  const { data: profile } = await supabase
    .from("profiles")
    .select("*")
    .eq("handle", handle)
    .maybeSingle();
  if (!profile) notFound();

  const isMe = user?.id === profile.id;

  const [{ data: allBadges }, { data: theirBadges }, { data: friendship }] =
    await Promise.all([
      supabase.from("badges").select("*").order("tier"),
      supabase.from("user_badges").select("badge_id").eq("user_id", profile.id),
      user && !isMe
        ? supabase
            .from("friendships")
            .select("*")
            .eq("user_a", user.id < profile.id ? user.id : profile.id)
            .eq("user_b", user.id < profile.id ? profile.id : user.id)
            .maybeSingle()
        : Promise.resolve({ data: null }),
    ]);

  const earned = new Set((theirBadges ?? []).map((b) => b.badge_id));
  const badges: BadgeInfo[] = (allBadges ?? [])
    .map((b) => ({ ...b, earned: earned.has(b.id) }))
    .filter((b) => b.earned);

  return (
    <main>
      <NavHeader back title={`@${profile.handle}`} />
      <div className="space-y-5 px-4 pt-4">
        <ProfileHeader profile={profile} />
        <div className="rounded-2xl bg-bg-elevated p-4">
          <XPBar xp={profile.xp} />
        </div>

        {!isMe && user && (
          <ProfileActions
            profileId={profile.id}
            handle={profile.handle!}
            friendshipStatus={friendship?.status ?? null}
          />
        )}

        <div>
          <p className="mb-2 text-[13px] uppercase tracking-wide text-label-2">
            Abzeichen ({badges.length})
          </p>
          {badges.length ? (
            <BadgeGrid badges={badges} />
          ) : (
            <p className="text-[14px] text-label-2">Noch keine Abzeichen.</p>
          )}
        </div>
      </div>
    </main>
  );
}
