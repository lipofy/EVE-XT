import { notFound } from "next/navigation";
import Link from "next/link";
import { supabaseServer } from "@/lib/supabase/server";
import { NavHeader } from "@/components/ios/NavHeader";
import { Pill } from "@/components/ios/misc";
import { Button } from "@/components/ios/Button";
import { SunBadge } from "@/components/venue/SunBadge";
import { WeatherStrip } from "@/components/venue/WeatherStrip";
import { PriceBoard } from "@/components/venue/PriceBoard";
import { ReviewSection } from "@/components/venue/ReviewSection";
import { CATEGORY_META, euro, timeAgo } from "@/lib/format";
import { Flame, MapPin } from "lucide-react";

export default async function VenuePage({
  params,
}: {
  params: Promise<{ slug: string }>;
}) {
  const { slug } = await params;
  const supabase = await supabaseServer();

  const { data: venue } = await supabase
    .from("venues")
    .select("*, stadtteile(name)")
    .eq("slug", slug)
    .maybeSingle();
  if (!venue) notFound();

  const [{ data: busyRows }, { data: promo }, { data: recentCheckins }] =
    await Promise.all([
      supabase.rpc("get_busy_venues"),
      supabase
        .from("promos_live_now")
        .select("*")
        .eq("venue_id", venue.id)
        .limit(1)
        .maybeSingle(),
      supabase
        .from("checkins")
        .select("id,kind,created_at,profiles(handle,display_name,avatar_config)")
        .eq("venue_id", venue.id)
        .order("created_at", { ascending: false })
        .limit(10),
    ]);

  const busy = Number(
    busyRows?.find((b) => b.venue_id === venue.id)?.people_2h ?? 0
  );
  const cat = CATEGORY_META[venue.category];

  return (
    <main>
      <NavHeader back title={venue.name} />
      <div className="space-y-4 px-4 pt-4">
        <div>
          <h1 className="text-[26px] font-bold leading-tight">
            {cat?.emoji} {venue.name}
          </h1>
          <div className="mt-2 flex flex-wrap items-center gap-2">
            <Pill>{cat?.label}</Pill>
            {venue.stadtteile?.name && <Pill>{venue.stadtteile.name}</Pill>}
            {busy > 0 && (
              <Pill tone="orange">
                <Flame size={13} /> {busy} {busy === 1 ? "Person" : "Leute"} gerade da
              </Pill>
            )}
            {venue.verified && <Pill tone="blue">✓ Verifiziert</Pill>}
          </div>
          {venue.address && (
            <p className="mt-2 flex items-center gap-1 text-[14px] text-label-2">
              <MapPin size={14} /> {venue.address}
            </p>
          )}
        </div>

        {promo && (
          <div className="rounded-2xl bg-yellow/15 p-4">
            <p className="text-[16px] font-semibold">🎉 {promo.title}</p>
            {promo.description && (
              <p className="mt-0.5 text-[14px] text-label-2">{promo.description}</p>
            )}
            {promo.promo_price_cents && (
              <p className="mt-1 text-[14px]">
                <span className="font-bold">{euro(promo.promo_price_cents)}</span>{" "}
                <span className="text-label-2">
                  bis {String(promo.end_time).slice(0, 5)} Uhr
                </span>
              </p>
            )}
          </div>
        )}

        {venue.has_terrace && (
          <div className="rounded-2xl bg-bg-elevated p-4">
            <p className="mb-2 text-[13px] uppercase tracking-wide text-label-2">
              Terrasse & Wetter
            </p>
            <div className="space-y-2">
              <SunBadge venue={venue} />
              <WeatherStrip lat={venue.lat} lng={venue.lng} />
            </div>
          </div>
        )}
        {!venue.has_terrace && (
          <div className="rounded-2xl bg-bg-elevated p-4">
            <p className="mb-2 text-[13px] uppercase tracking-wide text-label-2">
              Wetter
            </p>
            <WeatherStrip lat={venue.lat} lng={venue.lng} />
          </div>
        )}

        <PriceBoard venueId={venue.id} />

        {!!recentCheckins?.length && (
          <div className="rounded-2xl bg-bg-elevated p-4">
            <p className="mb-2 text-[13px] uppercase tracking-wide text-label-2">
              Zuletzt hier
            </p>
            <div className="space-y-1.5">
              {recentCheckins.map((c) => (
                <p key={c.id} className="text-[14px] text-label-2">
                  <Link
                    href={`/profile/${c.profiles?.handle}`}
                    className="font-medium text-label"
                  >
                    {c.profiles?.display_name || c.profiles?.handle}
                  </Link>{" "}
                  · {timeAgo(c.created_at)}
                </p>
              ))}
            </div>
          </div>
        )}

        <ReviewSection venueId={venue.id} />

        <Link href={`/checkin?venue=${venue.slug}`} className="block pb-4">
          <Button>Hier einchecken 🍺</Button>
        </Link>
      </div>
    </main>
  );
}
