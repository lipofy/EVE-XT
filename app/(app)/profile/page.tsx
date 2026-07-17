import { redirect } from "next/navigation";
import Link from "next/link";
import { supabaseServer } from "@/lib/supabase/server";
import { LargeTitle } from "@/components/ios/NavHeader";
import { ListGroup, ListItem } from "@/components/ios/ListGroup";
import { XPBar } from "@/components/gamification/XPBar";
import { BadgeGrid, type BadgeInfo } from "@/components/gamification/BadgeGrid";
import { ProfileHeader, SignOutItem } from "./profile-client";
import { Beer, Flame, MapPin, Store, Users } from "lucide-react";

export default async function ProfilePage() {
  const supabase = await supabaseServer();
  const {
    data: { user },
  } = await supabase.auth.getUser();
  if (!user) redirect("/login");

  const [{ data: profile }, { data: allBadges }, { data: myBadges }, { data: streak }, checkinsRes, venuesRes] =
    await Promise.all([
      supabase.from("profiles").select("*").eq("id", user.id).single(),
      supabase.from("badges").select("*").order("tier"),
      supabase.from("user_badges").select("badge_id,awarded_at").eq("user_id", user.id),
      supabase.from("streaks").select("*").eq("user_id", user.id).maybeSingle(),
      supabase
        .from("checkins")
        .select("id", { count: "exact", head: true })
        .eq("user_id", user.id),
      supabase.from("checkins").select("venue_id").eq("user_id", user.id),
    ]);

  if (!profile) redirect("/onboarding");

  const distinctVenues = new Set((venuesRes.data ?? []).map((c) => c.venue_id)).size;
  const earnedIds = new Map((myBadges ?? []).map((b) => [b.badge_id, b.awarded_at]));
  const badges: BadgeInfo[] = (allBadges ?? []).map((b) => ({
    ...b,
    earned: earnedIds.has(b.id),
    awarded_at: earnedIds.get(b.id),
  }));

  return (
    <main>
      <div className="ios-material sticky top-0 z-30 safe-top">
        <LargeTitle>Profil</LargeTitle>
      </div>

      <div className="space-y-5 px-4 pt-2">
        <ProfileHeader profile={profile} />

        <div className="rounded-2xl bg-bg-elevated p-4">
          <XPBar xp={profile.xp} />
        </div>

        <div className="grid grid-cols-3 gap-2">
          <div className="rounded-2xl bg-bg-elevated p-3 text-center">
            <Beer className="mx-auto mb-1 text-amber" size={20} />
            <p className="text-[18px] font-bold">{checkinsRes.count ?? 0}</p>
            <p className="text-[11px] text-label-2">Check-ins</p>
          </div>
          <div className="rounded-2xl bg-bg-elevated p-3 text-center">
            <MapPin className="mx-auto mb-1 text-tint" size={20} />
            <p className="text-[18px] font-bold">{distinctVenues}</p>
            <p className="text-[11px] text-label-2">Lokale</p>
          </div>
          <div className="rounded-2xl bg-bg-elevated p-3 text-center">
            <Flame className="mx-auto mb-1 text-orange" size={20} />
            <p className="text-[18px] font-bold">{streak?.current_days ?? 0}</p>
            <p className="text-[11px] text-label-2">Tage-Serie</p>
          </div>
        </div>

        <div>
          <p className="mb-2 text-[13px] uppercase tracking-wide text-label-2">
            Abzeichen ({earnedIds.size}/{badges.length})
          </p>
          <BadgeGrid badges={badges} />
        </div>

        <ListGroup>
          <Link href="/friends">
            <ListItem
              icon={<Users size={22} className="text-tint" />}
              title="Freunde"
              chevron
            />
          </Link>
          <Link href="/b2b">
            <ListItem
              icon={<Store size={22} className="text-indigo" />}
              title="Mein Lokal (B2B)"
              subtitle="Preise & Aktionen pflegen"
              chevron
            />
          </Link>
          <SignOutItem />
        </ListGroup>

        <p className="pb-6 text-center text-[11px] text-label-3">
          Lokal-Daten © OpenStreetMap-Mitwirkende (ODbL)
        </p>
      </div>
    </main>
  );
}
