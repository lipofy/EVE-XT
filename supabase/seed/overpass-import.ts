/**
 * One-time import of Munich venues + district boundaries from OpenStreetMap
 * via the Overpass API. Raw responses are cached in .cache/ so the API is
 * only hit once (be a good citizen). Produces:
 *   - supabase/seed/venues.json      (~280 ranked venues)
 *   - supabase/seed/stadtteile.geojson (admin_level=10 districts)
 *
 * Data © OpenStreetMap contributors (ODbL) — attribution required in-app.
 *
 * Run: npx tsx supabase/seed/overpass-import.ts
 */
import { mkdirSync, readFileSync, writeFileSync, existsSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import osmtogeojson from "osmtogeojson";

const DIR = dirname(fileURLToPath(import.meta.url));
const CACHE = join(DIR, ".cache");
mkdirSync(CACHE, { recursive: true });

const MIRRORS = [
  "https://overpass-api.de/api/interpreter",
  "https://overpass.kumi.systems/api/interpreter",
  "https://overpass.private.coffee/api/interpreter",
];
const UA = "prost-muenchen-seed/1.0 (one-time import; contact: lipofy@gmail.com)";

// Munich official boundary (AGS 09162000)
const VENUES_QL = `
[out:json][timeout:90];
area["de:amtlicher_gemeindeschluessel"="09162000"]->.muc;
(
  nwr(area.muc)[amenity=biergarten][name];
  nwr(area.muc)[amenity=bar][name];
  nwr(area.muc)[amenity=pub][name];
  nwr(area.muc)[amenity=cafe][name];
  nwr(area.muc)[amenity=restaurant][name][outdoor_seating=yes];
);
out center tags;
`;

const DISTRICTS_QL = `
[out:json][timeout:90];
area["de:amtlicher_gemeindeschluessel"="09162000"]->.muc;
rel(area.muc)[boundary=administrative][admin_level=10];
out geom;
`;

async function cachedFetch(name: string, query: string) {
  const file = join(CACHE, name);
  if (existsSync(file)) {
    console.log(`cache hit: ${name}`);
    return JSON.parse(readFileSync(file, "utf8"));
  }
  let lastErr: unknown;
  for (const mirror of MIRRORS) {
    try {
      console.log(`fetching ${name} from ${new URL(mirror).host}…`);
      const res = await fetch(mirror, {
        method: "POST",
        headers: { "Content-Type": "application/x-www-form-urlencoded", "User-Agent": UA },
        body: "data=" + encodeURIComponent(query),
      });
      if (!res.ok) throw new Error(`Overpass ${res.status}: ${(await res.text()).slice(0, 300)}`);
      const json = await res.json();
      writeFileSync(file, JSON.stringify(json));
      return json;
    } catch (e) {
      lastErr = e;
      console.warn(`  mirror failed: ${e instanceof Error ? e.message.slice(0, 120) : e}`);
      await new Promise((r) => setTimeout(r, 3000));
    }
  }
  throw lastErr;
}

type OsmElement = {
  type: "node" | "way" | "relation";
  id: number;
  lat?: number;
  lon?: number;
  center?: { lat: number; lon: number };
  tags: Record<string, string>;
};

// central districts get priority so the list is useful on day one
const INNER_DISTRICTS_BBOX = { latMin: 48.09, latMax: 48.19, lngMin: 11.49, lngMax: 11.64 };

function slugify(name: string, id: number) {
  const base = name
    .toLowerCase()
    .replace(/ä/g, "ae").replace(/ö/g, "oe").replace(/ü/g, "ue").replace(/ß/g, "ss")
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, 50);
  return `${base}-${id.toString(36)}`;
}

async function main() {
  const raw = await cachedFetch("venues.raw.json", VENUES_QL);

  const elements: OsmElement[] = raw.elements.filter((e: OsmElement) => e.tags?.name);
  const seen = new Map<string, OsmElement>();

  const catOf = (t: Record<string, string>) =>
    t.amenity === "biergarten" || t.biergarten === "yes"
      ? "biergarten"
      : (t.amenity as string);

  type Venue = {
    osm_id: number;
    slug: string;
    name: string;
    category: string;
    lat: number;
    lng: number;
    address: string | null;
    website: string | null;
    has_terrace: boolean;
    osm_tags: Record<string, string>;
  };

  const venues: Venue[] = [];
  for (const e of elements) {
    const lat = e.lat ?? e.center?.lat;
    const lng = e.lon ?? e.center?.lon;
    if (!lat || !lng) continue;
    const cat = catOf(e.tags);
    if (!["bar", "pub", "biergarten", "restaurant", "cafe"].includes(cat)) continue;

    // dedupe by name + ~50m grid
    const key = `${e.tags.name.toLowerCase()}|${lat.toFixed(3)}|${lng.toFixed(3)}`;
    if (seen.has(key)) continue;
    seen.set(key, e);

    const addr =
      e.tags["addr:street"] && e.tags["addr:housenumber"]
        ? `${e.tags["addr:street"]} ${e.tags["addr:housenumber"]}`
        : null;

    venues.push({
      osm_id: e.id,
      slug: slugify(e.tags.name, e.id),
      name: e.tags.name,
      category: cat,
      lat,
      lng,
      address: addr,
      website: e.tags.website ?? e.tags["contact:website"] ?? null,
      has_terrace:
        cat === "biergarten" ||
        e.tags.outdoor_seating === "yes" ||
        e.tags.outdoor_seating === "terrace",
      osm_tags: e.tags,
    });
  }

  // ranking: all biergartens, then terraced bars/pubs/cafes in the inner city,
  // then the rest by category preference; cap at ~290
  const inInner = (v: Venue) =>
    v.lat >= INNER_DISTRICTS_BBOX.latMin &&
    v.lat <= INNER_DISTRICTS_BBOX.latMax &&
    v.lng >= INNER_DISTRICTS_BBOX.lngMin &&
    v.lng <= INNER_DISTRICTS_BBOX.lngMax;

  const score = (v: Venue) =>
    (v.category === "biergarten" ? 1000 : 0) +
    (v.has_terrace ? 100 : 0) +
    (inInner(v) ? 50 : 0) +
    ({ bar: 30, pub: 25, cafe: 12, restaurant: 10 }[v.category] ?? 0) +
    (v.website ? 5 : 0) +
    (v.address ? 5 : 0);

  venues.sort((a, b) => score(b) - score(a));
  const picked = venues.slice(0, 290);

  writeFileSync(join(DIR, "venues.json"), JSON.stringify(picked, null, 1));
  const byCat: Record<string, number> = {};
  picked.forEach((v) => (byCat[v.category] = (byCat[v.category] ?? 0) + 1));
  console.log(`venues picked: ${picked.length}`, byCat);

  // district polygons are a nice-to-have — the seed falls back to Bezirk
  // centroids when this fetch fails (Overpass is flaky for big relations)
  try {
    const districtsRaw = await cachedFetch("districts.raw.json", DISTRICTS_QL);
    const districtsGeo = osmtogeojson(districtsRaw);
    const districts = {
      type: "FeatureCollection",
      features: districtsGeo.features
        .filter((f) => f.geometry?.type === "Polygon" || f.geometry?.type === "MultiPolygon")
        .map((f) => ({
          type: "Feature",
          properties: { name: f.properties?.name ?? "Unbekannt" },
          geometry: f.geometry,
        })),
    };
    writeFileSync(join(DIR, "stadtteile.geojson"), JSON.stringify(districts));
    console.log(`districts: ${districts.features.length}`);
  } catch (e) {
    console.warn("districts fetch failed — seed will use centroid fallback:", e instanceof Error ? e.message.slice(0, 120) : e);
  }
}

main().catch((e) => {
  console.error(e);
  process.exit(1);
});
