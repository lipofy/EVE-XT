export function euro(cents: number) {
  return (cents / 100).toLocaleString("de-DE", {
    style: "currency",
    currency: "EUR",
  });
}

export function timeAgo(iso: string) {
  const s = (Date.now() - new Date(iso).getTime()) / 1000;
  if (s < 60) return "gerade eben";
  if (s < 3600) return `vor ${Math.floor(s / 60)} Min.`;
  if (s < 86400) return `vor ${Math.floor(s / 3600)} Std.`;
  const d = Math.floor(s / 86400);
  return d === 1 ? "gestern" : `vor ${d} Tagen`;
}

export function distanceLabel(m: number) {
  return m < 1000 ? `${Math.round(m / 10) * 10} m` : `${(m / 1000).toFixed(1).replace(".", ",")} km`;
}

export const KIND_META: Record<
  string,
  { emoji: string; label: string; verb: string }
> = {
  beer: { emoji: "🍺", label: "Bier", verb: "trinkt ein Bier" },
  aperol: { emoji: "🍹", label: "Aperol", verb: "gönnt sich einen Aperol" },
  food: { emoji: "🍽️", label: "Essen", verb: "isst was Gutes" },
  water: { emoji: "💧", label: "Zwischen-Wasser", verb: "trinkt ein Zwischen-Wasser" },
  other: { emoji: "🥂", label: "Sonstiges", verb: "ist eingecheckt" },
};

export const CATEGORY_META: Record<string, { emoji: string; label: string }> = {
  biergarten: { emoji: "🌳", label: "Biergarten" },
  bar: { emoji: "🍸", label: "Bar" },
  pub: { emoji: "🍻", label: "Pub" },
  restaurant: { emoji: "🍽️", label: "Restaurant" },
  cafe: { emoji: "☕", label: "Café" },
};
