import { NextRequest, NextResponse } from "next/server";
import { supabaseAdmin } from "@/lib/supabase/server";
import { gridKey, type HourlyWeather } from "@/lib/weather";

export const revalidate = 1800;

const OPEN_METEO = "https://api.open-meteo.com/v1/forecast";

export async function GET(req: NextRequest) {
  const lat = parseFloat(req.nextUrl.searchParams.get("lat") ?? "");
  const lng = parseFloat(req.nextUrl.searchParams.get("lng") ?? "");
  if (!isFinite(lat) || !isFinite(lng)) {
    return NextResponse.json({ error: "lat/lng required" }, { status: 400 });
  }

  const key = gridKey(lat, lng);
  const admin = supabaseAdmin();

  const { data: cached } = await admin
    .from("weather_cache")
    .select("payload, fetched_at")
    .eq("grid_key", key)
    .maybeSingle();

  if (
    cached &&
    Date.now() - new Date(cached.fetched_at).getTime() < 60 * 60 * 1000
  ) {
    return NextResponse.json(cached.payload, {
      headers: { "Cache-Control": "public, s-maxage=1800" },
    });
  }

  const [gLat, gLng] = key.split(",").map(Number);
  const url =
    `${OPEN_METEO}?latitude=${gLat}&longitude=${gLng}` +
    `&hourly=temperature_2m,precipitation_probability,precipitation,cloud_cover,wind_speed_10m` +
    `&timezone=Europe%2FBerlin&forecast_days=2`;

  const res = await fetch(url, { next: { revalidate: 1800 } });
  if (!res.ok) {
    if (cached) return NextResponse.json(cached.payload);
    return NextResponse.json({ error: "weather upstream failed" }, { status: 502 });
  }
  const json = await res.json();
  const payload: { hourly: HourlyWeather } = { hourly: json.hourly };

  await admin
    .from("weather_cache")
    .upsert({ grid_key: key, payload, fetched_at: new Date().toISOString() });

  return NextResponse.json(payload, {
    headers: { "Cache-Control": "public, s-maxage=1800" },
  });
}
