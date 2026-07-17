"use client";

import { useQuery } from "@tanstack/react-query";
import { summarize, terraceVerdict, type HourlyWeather } from "@/lib/weather";
import { CloudRain, Thermometer, Wind } from "lucide-react";
import { Pill } from "@/components/ios/misc";

export function WeatherStrip({ lat, lng }: { lat: number; lng: number }) {
  const { data } = useQuery({
    queryKey: ["weather", lat.toFixed(2), lng.toFixed(2)],
    staleTime: 30 * 60_000,
    queryFn: async () => {
      const res = await fetch(`/api/weather?lat=${lat}&lng=${lng}`);
      if (!res.ok) throw new Error("weather failed");
      return (await res.json()) as { hourly: HourlyWeather };
    },
  });

  if (!data?.hourly) return null;
  const w = summarize(data.hourly);
  const verdict = terraceVerdict(w);

  return (
    <div className="flex flex-wrap items-center gap-2">
      <Pill tone={verdict.good ? "green" : "gray"}>
        {verdict.good ? "☀️" : "🌥️"} {verdict.text}
      </Pill>
      <span className="flex items-center gap-1 text-[13px] text-label-2">
        <Thermometer size={13} /> {Math.round(w.temp)}°
      </span>
      <span className="flex items-center gap-1 text-[13px] text-label-2">
        <CloudRain size={13} /> {w.precipProb}%
        {w.rainFreeUntil && w.precipProb < 30 && ` · trocken bis ${w.rainFreeUntil}`}
      </span>
      <span className="flex items-center gap-1 text-[13px] text-label-2">
        <Wind size={13} /> {Math.round(w.wind)} km/h
      </span>
    </div>
  );
}
