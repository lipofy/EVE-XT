export type HourlyWeather = {
  time: string[];
  temperature_2m: number[];
  precipitation_probability: number[];
  precipitation: number[];
  cloud_cover: number[];
  wind_speed_10m: number[];
};

export type WeatherNow = {
  temp: number;
  precipProb: number;
  cloudCover: number;
  wind: number;
  /** 0–100: how nice is it on a terrace right now/next hours */
  terraceScore: number;
  rainFreeUntil: string | null; // "21:00" etc., within today
};

/** Munich collapses into a handful of 0.05° cells → tiny upstream call volume. */
export function gridKey(lat: number, lng: number) {
  const r = (x: number) => (Math.round(x / 0.05) * 0.05).toFixed(2);
  return `${r(lat)},${r(lng)}`;
}

export function summarize(hourly: HourlyWeather, now = new Date()): WeatherNow {
  const idx = hourly.time.findIndex((t) => new Date(t) >= now);
  const i = Math.max(0, idx === -1 ? hourly.time.length - 1 : idx);

  const temp = hourly.temperature_2m[i];
  const precipProb = hourly.precipitation_probability[i] ?? 0;
  const cloudCover = hourly.cloud_cover[i] ?? 0;
  const wind = hourly.wind_speed_10m[i] ?? 0;

  // find how long it stays rain-free (<30% prob) today
  let rainFreeUntil: string | null = null;
  const today = new Date(now).toDateString();
  for (let j = i; j < hourly.time.length; j++) {
    const t = new Date(hourly.time[j]);
    if (t.toDateString() !== today) break;
    if ((hourly.precipitation_probability[j] ?? 0) >= 30) break;
    rainFreeUntil = t.toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit" });
  }

  // terrace score: warm, dry, not stormy
  let score = 0;
  score += Math.max(0, Math.min(50, (temp - 10) * 3.5)); // 10°→0, 24°+→~50
  score += Math.max(0, 30 - precipProb * 0.3) + (precipProb < 30 ? 10 : 0);
  score += Math.max(0, 10 - wind * 0.35);
  const terraceScore = Math.round(Math.max(0, Math.min(100, score)));

  return { temp, precipProb, cloudCover, wind, terraceScore, rainFreeUntil };
}

export function terraceVerdict(w: WeatherNow): { text: string; good: boolean } {
  if (w.terraceScore >= 65) return { text: "Biergarten-Wetter", good: true };
  if (w.terraceScore >= 45) return { text: "Geht scho", good: true };
  return { text: "Eher drinnen", good: false };
}
