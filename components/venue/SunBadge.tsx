"use client";

import { useMemo } from "react";
import { terraceSunWindow } from "@/lib/sun";
import { Pill } from "@/components/ios/misc";
import { Sun, Sunset } from "lucide-react";

export function SunBadge({
  venue,
}: {
  venue: {
    lat: number;
    lng: number;
    has_terrace: boolean;
    terrace_azimuth: number | null;
    terrace_horizon_elevation: number | null;
  };
}) {
  const sun = useMemo(() => terraceSunWindow(venue), [venue]);
  if (!venue.has_terrace) return null;
  return (
    <Pill tone={sun.inSunNow ? "amber" : "gray"}>
      {sun.inSunNow ? <Sun size={13} /> : <Sunset size={13} />}
      {sun.label}
    </Pill>
  );
}
