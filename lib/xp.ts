/** level = floor(sqrt(xp / 50)) — matches the generated column in profiles */
export function levelForXp(xp: number) {
  return Math.floor(Math.sqrt(Math.max(0, xp) / 50));
}

export function levelProgress(xp: number) {
  const level = levelForXp(xp);
  const cur = 50 * level * level;
  const next = 50 * (level + 1) * (level + 1);
  return { level, cur, next, pct: Math.min(100, ((xp - cur) / (next - cur)) * 100 ) };
}

export const LEVEL_TITLES = [
  "Frischling",       // 0
  "Spezi-Novize",     // 1
  "Halbe-Held",       // 2
  "Maß-Meister",      // 3
  "Biergarten-Baron", // 4
  "Schankwart",       // 5
  "Wiesn-Veteran",    // 6
  "Braumeister",      // 7
  "Lokal-Legende",    // 8
];

export function levelTitle(level: number) {
  return LEVEL_TITLES[Math.min(level, LEVEL_TITLES.length - 1)];
}
