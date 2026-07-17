import * as SunCalc from "suncalc";

export type SunWindow = {
  /** terrace data present → full computation, else only sunset info */
  hasTerraceData: boolean;
  inSunNow: boolean;
  /** when direct sun leaves the terrace (or null if already gone / unknown) */
  sunUntil: Date | null;
  sunset: Date;
  label: string;
};

const STEP_MIN = 10;

/**
 * Does the sun currently hit a terrace facing `terraceAzimuth`?
 * Sun must be above the local horizon (buildings!) and within the 180° half-space
 * the terrace opens towards.
 */
function sunHits(
  date: Date,
  lat: number,
  lng: number,
  terraceAzimuth: number,
  horizonElevationDeg: number
): boolean {
  const pos = SunCalc.getPosition(date, lat, lng);
  const elevationDeg = (pos.altitude * 180) / Math.PI;
  if (elevationDeg <= horizonElevationDeg) return false;
  // suncalc azimuth: 0 = south, positive westwards → convert to compass (0 = north)
  const compass = ((pos.azimuth * 180) / Math.PI + 180 + 360) % 360;
  let diff = Math.abs(compass - terraceAzimuth);
  if (diff > 180) diff = 360 - diff;
  return diff < 90;
}

export function terraceSunWindow(
  venue: {
    lat: number;
    lng: number;
    terrace_azimuth: number | null;
    terrace_horizon_elevation: number | null;
    has_terrace: boolean;
  },
  now: Date = new Date()
): SunWindow {
  const { lat, lng } = venue;
  const times = SunCalc.getTimes(now, lat, lng);
  // Munich is far from the polar circle — sunset always exists here
  const sunset = times.sunset!;

  if (venue.terrace_azimuth == null) {
    const label =
      now < sunset
        ? `Sonnenuntergang ${sunset.toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit" })} Uhr`
        : "Sonne ist untergegangen";
    return { hasTerraceData: false, inSunNow: false, sunUntil: null, sunset, label };
  }

  const horizon = venue.terrace_horizon_elevation ?? 10;
  const inSunNow = sunHits(now, lat, lng, venue.terrace_azimuth, horizon);

  let sunUntil: Date | null = null;
  if (inSunNow) {
    let t = new Date(now);
    while (t < sunset) {
      const next = new Date(t.getTime() + STEP_MIN * 60_000);
      if (!sunHits(next, lat, lng, venue.terrace_azimuth, horizon)) break;
      t = next;
    }
    sunUntil = t;
  }

  let label: string;
  if (inSunNow && sunUntil) {
    const hrs = (sunUntil.getTime() - now.getTime()) / 3_600_000;
    label =
      hrs >= 0.75
        ? `Terrasse noch ~${hrs.toFixed(1).replace(".", ",")} Std. in der Sonne`
        : "Terrasse noch kurz in der Sonne";
  } else if (now < sunset) {
    // maybe the sun comes around later today?
    let t = new Date(now);
    let comesAt: Date | null = null;
    while (t < sunset) {
      t = new Date(t.getTime() + STEP_MIN * 60_000);
      if (sunHits(t, lat, lng, venue.terrace_azimuth, horizon)) {
        comesAt = t;
        break;
      }
    }
    label = comesAt
      ? `Sonne ab ca. ${comesAt.toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit" })} Uhr auf der Terrasse`
      : "Terrasse heute im Schatten";
  } else {
    label = "Sonne ist untergegangen";
  }

  return { hasTerraceData: true, inSunNow, sunUntil, sunset, label };
}
