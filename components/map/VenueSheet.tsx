"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { Sheet } from "@/components/ios/Sheet";
import { Button } from "@/components/ios/Button";
import { Pill } from "@/components/ios/misc";
import { SunBadge } from "@/components/venue/SunBadge";
import { WeatherStrip } from "@/components/venue/WeatherStrip";
import { supabaseBrowser } from "@/lib/supabase/client";
import { CATEGORY_META, euro } from "@/lib/format";
import type { MapVenue } from "@/components/map/VenueMap";
import { Flame, Users } from "lucide-react";

export function VenueSheet({
  venue,
  busyCount,
  onClose,
}: {
  venue: MapVenue | null;
  busyCount: number;
  onClose: () => void;
}) {
  const supabase = supabaseBrowser();

  const { data: prices } = useQuery({
    queryKey: ["best-prices", venue?.id],
    enabled: !!venue,
    queryFn: async () => {
      const { data } = await supabase
        .from("venue_best_prices")
        .select("*")
        .eq("venue_id", venue!.id);
      return data ?? [];
    },
  });

  const { data: promo } = useQuery({
    queryKey: ["live-promo", venue?.id],
    enabled: !!venue,
    queryFn: async () => {
      const { data } = await supabase
        .from("promos_live_now")
        .select("*")
        .eq("venue_id", venue!.id)
        .limit(1)
        .maybeSingle();
      return data;
    },
  });

  const beer = prices?.find((p) => p.item === "helles_05");
  const aperol = prices?.find((p) => p.item === "aperol_spritz");
  const cat = venue ? CATEGORY_META[venue.category] : null;

  return (
    <Sheet open={!!venue} onClose={onClose}>
      {venue && (
        <div className="space-y-3 px-4">
          <div>
            <h2 className="text-[22px] font-bold leading-tight">
              {cat?.emoji} {venue.name}
            </h2>
            <div className="mt-1.5 flex flex-wrap items-center gap-2">
              <Pill>{cat?.label}</Pill>
              {busyCount > 0 && (
                <Pill tone="orange">
                  <Flame size={13} />
                  {busyCount} {busyCount === 1 ? "Person" : "Leute"} gerade da
                </Pill>
              )}
              <SunBadge venue={venue} />
            </div>
          </div>

          {promo && (
            <div className="rounded-xl bg-yellow/15 p-3">
              <p className="text-[14px] font-semibold">🎉 {promo.title}</p>
              {promo.promo_price_cents && (
                <p className="text-[13px] text-label-2">
                  jetzt {euro(promo.promo_price_cents)} — bis{" "}
                  {String(promo.end_time).slice(0, 5)} Uhr
                </p>
              )}
            </div>
          )}

          <WeatherStrip lat={venue.lat} lng={venue.lng} />

          {(beer?.price_cents != null || aperol?.price_cents != null) && (
            <div className="flex gap-3">
              {beer?.price_cents != null && (
                <div className="flex-1 rounded-xl bg-fill-2 p-3 text-center">
                  <p className="text-[12px] text-label-2">Helles 0,5 l</p>
                  <p className="text-[18px] font-bold">{euro(beer.price_cents)}</p>
                </div>
              )}
              {aperol?.price_cents != null && (
                <div className="flex-1 rounded-xl bg-fill-2 p-3 text-center">
                  <p className="text-[12px] text-label-2">Aperol Spritz</p>
                  <p className="text-[18px] font-bold">{euro(aperol.price_cents)}</p>
                </div>
              )}
            </div>
          )}

          <div className="flex gap-2 pb-2">
            <Link href={`/venue/${venue.slug}`} className="flex-1">
              <Button variant="tinted">Details</Button>
            </Link>
            <Link href={`/checkin?venue=${venue.slug}`} className="flex-1">
              <Button>
                <span className="flex items-center justify-center gap-1.5">
                  <Users size={18} /> Einchecken
                </span>
              </Button>
            </Link>
          </div>
        </div>
      )}
    </Sheet>
  );
}
