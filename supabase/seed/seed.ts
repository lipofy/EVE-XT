/**
 * Seeds the database with Munich venues, districts and (optionally) demo data.
 *
 *   npx tsx supabase/seed/seed.ts           # venues + stadtteile + enrichment
 *   npx tsx supabase/seed/seed.ts --demo    # ... plus 4 demo users with activity
 *
 * Idempotent: venues upsert on osm_id, demo users are recreated only if missing.
 * Requires DATABASE_URL + NEXT_PUBLIC_SUPABASE_URL + SUPABASE_SERVICE_ROLE_KEY
 * (read from .env.local automatically).
 */
import { readFileSync, existsSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import postgres from "postgres";
import { createClient } from "@supabase/supabase-js";

const DIR = dirname(fileURLToPath(import.meta.url));
const ROOT = join(DIR, "..", "..");

// minimal .env.local loader (no dotenv dependency)
if (existsSync(join(ROOT, ".env.local"))) {
  for (const line of readFileSync(join(ROOT, ".env.local"), "utf8").split("\n")) {
    const m = line.match(/^([A-Z0-9_]+)=(.*)$/);
    if (m && !process.env[m[1]]) process.env[m[1]] = m[2];
  }
}

const sql = postgres(process.env.DATABASE_URL!);
const admin = createClient(
  process.env.NEXT_PUBLIC_SUPABASE_URL!,
  process.env.SUPABASE_SERVICE_ROLE_KEY!,
  { auth: { persistSession: false } }
);

// fallback when no district polygons are available: nearest Stadtbezirk centroid
const BEZIRKE: [string, number, number][] = [
  ["Altstadt-Lehel", 48.138, 11.578],
  ["Ludwigsvorstadt-Isarvorstadt", 48.127, 11.563],
  ["Maxvorstadt", 48.15, 11.567],
  ["Schwabing-West", 48.163, 11.567],
  ["Au-Haidhausen", 48.128, 11.595],
  ["Sendling", 48.113, 11.545],
  ["Sendling-Westpark", 48.117, 11.519],
  ["Schwanthalerhöhe", 48.134, 11.539],
  ["Neuhausen-Nymphenburg", 48.154, 11.531],
  ["Moosach", 48.18, 11.51],
  ["Milbertshofen-Am Hart", 48.192, 11.569],
  ["Schwabing-Freimann", 48.174, 11.59],
  ["Bogenhausen", 48.153, 11.62],
  ["Berg am Laim", 48.126, 11.632],
  ["Trudering-Riem", 48.126, 11.66],
  ["Ramersdorf-Perlach", 48.1, 11.61],
  ["Obergiesing-Fasangarten", 48.106, 11.585],
  ["Untergiesing-Harlaching", 48.098, 11.57],
  ["Thalkirchen-Obersendling-Forstenried", 48.08, 11.52],
  ["Hadern", 48.115, 11.483],
  ["Pasing-Obermenzing", 48.145, 11.46],
  ["Aubing-Lochhausen-Langwied", 48.16, 11.41],
  ["Allach-Untermenzing", 48.195, 11.465],
  ["Feldmoching-Hasenbergl", 48.212, 11.545],
  ["Laim", 48.135, 11.505],
];

async function seedStadtteile() {
  const geoPath = join(DIR, "stadtteile.geojson");
  if (existsSync(geoPath)) {
    const geo = JSON.parse(readFileSync(geoPath, "utf8"));
    console.log(`stadtteile: ${geo.features.length} polygons`);
    for (const f of geo.features) {
      await sql`
        insert into stadtteile (name, geom)
        values (${f.properties.name}, st_multi(st_geomfromgeojson(${JSON.stringify(f.geometry)})))
        on conflict (name) do update set geom = excluded.geom
      `;
    }
    return true;
  }
  console.log("stadtteile: no polygons, seeding Bezirk centroids (nearest-match fallback)");
  for (const [name] of BEZIRKE) {
    await sql`insert into stadtteile (name) values (${name}) on conflict (name) do nothing`;
  }
  return false;
}

async function seedVenues(hasPolygons: boolean) {
  const venues = JSON.parse(readFileSync(join(DIR, "venues.json"), "utf8"));
  console.log(`venues: upserting ${venues.length}`);
  for (const v of venues) {
    await sql`
      insert into venues (osm_id, slug, name, category, lat, lng, address, website, has_terrace, osm_tags)
      values (${v.osm_id}, ${v.slug}, ${v.name}, ${v.category}, ${v.lat}, ${v.lng},
              ${v.address}, ${v.website}, ${v.has_terrace}, ${sql.json(v.osm_tags)})
      on conflict (osm_id) do update set
        name = excluded.name, category = excluded.category,
        lat = excluded.lat, lng = excluded.lng,
        address = excluded.address, website = excluded.website,
        has_terrace = venues.has_terrace or excluded.has_terrace,
        osm_tags = excluded.osm_tags
    `;
  }

  if (hasPolygons) {
    await sql`
      update venues v set stadtteil_id = s.id
      from stadtteile s
      where s.geom is not null
        and st_covers(s.geom, st_setsrid(st_makepoint(v.lng, v.lat), 4326))
    `;
  }

  // centroid fallback for everything still unassigned (OSM polygons are often
  // incomplete for admin_level=10) — nearest Bezirk wins
  for (const [name] of BEZIRKE) {
    await sql`insert into stadtteile (name) values (${name}) on conflict (name) do nothing`;
  }
  const rows = await sql`select id, lat, lng from venues where stadtteil_id is null`;
  const ids = await sql`select id, name from stadtteile`;
  const idByName = new Map(ids.map((r) => [r.name, r.id]));
  for (const r of rows) {
    let best = BEZIRKE[0];
    let bestD = Infinity;
    for (const b of BEZIRKE) {
      const d = (b[1] - r.lat) ** 2 + ((b[2] - r.lng) * 0.67) ** 2;
      if (d < bestD) {
        bestD = d;
        best = b;
      }
    }
    await sql`update venues set stadtteil_id = ${idByName.get(best[0])} where id = ${r.id}`;
  }
  const assigned = await sql`select count(*)::int as n from venues where stadtteil_id is not null`;
  console.log(`venues: stadtteil assigned for ${assigned[0].n}`);
}

async function enrich() {
  const { venues } = JSON.parse(readFileSync(join(DIR, "enrich-top50.json"), "utf8"));
  let hits = 0;
  for (const e of venues) {
    const rows = await sql`
      update venues set
        terrace_azimuth = ${e.terrace_azimuth},
        terrace_horizon_elevation = ${e.horizon},
        has_terrace = true,
        verified = true
      where name ilike ${"%" + e.match + "%"}
      returning id
    `;
    if (rows.length) hits++;
    for (const row of rows) {
      // seed prices as community reports from the team account (created in demo step
      // or as a bare profile here)
      e._venueIds = [...(e._venueIds ?? []), row.id];
    }
  }
  console.log(`enrichment: matched ${hits}/${venues.length} venues`);
  return venues;
}

async function ensureUser(email: string, password: string, handle: string, displayName: string, avatar: Record<string, string | string[]>) {
  const { data: list } = await admin.auth.admin.listUsers({ perPage: 1000 });
  let user = list?.users.find((u) => u.email === email);
  if (!user) {
    const { data, error } = await admin.auth.admin.createUser({
      email,
      password,
      email_confirm: true,
    });
    if (error) throw error;
    user = data.user!;
  }
  await sql`
    insert into profiles (id, handle, display_name, avatar_config)
    values (${user.id}, ${handle}, ${displayName}, ${sql.json(avatar)})
    on conflict (id) do update set
      handle = excluded.handle,
      display_name = excluded.display_name,
      avatar_config = excluded.avatar_config
  `;
  return user.id;
}

async function seedPriceReports(enriched: { _venueIds?: string[]; helles?: number; aperol?: number }[]) {
  const teamId = await ensureUser(
    "team@demo.prost.local",
    "prost-demo-2026",
    "prost_team",
    "Prost Team",
    { style: "bottts", seed: "prost-team", backgroundColor: ["fde68a"] }
  );
  let n = 0;
  for (const e of enriched) {
    for (const venueId of e._venueIds ?? []) {
      for (const [item, cents] of [
        ["helles_05", e.helles],
        ["aperol_spritz", e.aperol],
      ] as const) {
        if (!cents) continue;
        const existing = await sql`
          select id from price_reports
          where venue_id = ${venueId} and item = ${item} and reported_by = ${teamId}
        `;
        if (!existing.length) {
          await sql`
            insert into price_reports (venue_id, item, price_cents, reported_by)
            values (${venueId}, ${item}, ${cents}, ${teamId})
          `;
          n++;
        }
      }
    }
  }
  console.log(`price reports seeded: ${n}`);
}

async function seedDemo() {
  console.log("demo: creating users & activity …");
  const users = [
    { name: "maxi", display: "Maxi", avatar: { style: "adventurer", seed: "maxi-7", backgroundColor: ["bfdbfe"] } },
    { name: "vroni", display: "Vroni", avatar: { style: "bigSmile", seed: "vroni-3", backgroundColor: ["fbcfe8"] } },
    { name: "basti", display: "Basti", avatar: { style: "openPeeps", seed: "basti-1", backgroundColor: ["bbf7d0"] } },
    { name: "resi", display: "Resi", avatar: { style: "funEmoji", seed: "resi-9", backgroundColor: ["e9d5ff"] } },
  ];
  const ids: Record<string, string> = {};
  for (const u of users) {
    ids[u.name] = await ensureUser(
      `${u.name}@demo.prost.local`,
      "prost-demo-2026",
      u.name,
      u.display,
      u.avatar
    );
  }

  // friendships: maxi<->vroni, maxi<->basti accepted; resi->maxi pending
  const pair = (x: string, y: string) => (x < y ? [x, y] : [y, x]);
  for (const [a, b, status, by] of [
    [ids.maxi, ids.vroni, "accepted", ids.vroni],
    [ids.maxi, ids.basti, "accepted", ids.maxi],
    [ids.vroni, ids.basti, "accepted", ids.basti],
    [ids.maxi, ids.resi, "pending", ids.resi],
  ] as const) {
    const [ua, ub] = pair(a, b);
    await sql`
      insert into friendships (user_a, user_b, requested_by, status, responded_at)
      values (${ua}, ${ub}, ${by}, ${status}, ${status === "accepted" ? new Date() : null})
      on conflict (user_a, user_b) do update set status = excluded.status
    `;
  }

  // check-ins across well-known venues, spread over the last days (backdated)
  const venues = await sql`
    select id, name, category from venues
    where verified = true or category = 'biergarten'
    order by verified desc limit 12
  `;
  if (venues.length) {
    const already = await sql`select count(*)::int as n from checkins`;
    if (already[0].n < 10) {
      const hours = (h: number) => new Date(Date.now() - h * 3600_000);
      const plan: [string, number, string, string | null, string][] = [
        // user, venue idx, kind, note, hours ago
        [ids.maxi, 0, "beer", "Endlich Feierabend 🍻", "50"],
        [ids.maxi, 0, "water", null, "49"],
        [ids.maxi, 1, "beer", "Sonne pur hier!", "26"],
        [ids.vroni, 1, "aperol", "Aperol o'clock ☀️", "25"],
        [ids.vroni, 2, "beer", null, "24"],
        [ids.basti, 3, "food", "Schweinsbraten 10/10", "22"],
        [ids.basti, 2, "beer", "Wer kommt dazu?", "1"],
        [ids.vroni, 0, "beer", "Bin am großen Tisch hinten", "1"],
        [ids.resi, 4, "beer", null, "0.5"],
      ];
      for (const [uid, vi, kind, note, h] of plan) {
        const v = venues[Math.min(vi, venues.length - 1)];
        await sql`
          insert into checkins (user_id, venue_id, kind, note, visibility, created_at)
          values (${uid}, ${v.id}, ${kind}, ${note}, 'public', ${hours(parseFloat(h))})
        `;
      }
      console.log(`demo check-ins: ${plan.length}`);
    }

    // reviews
    for (const [uid, vi, stars, body] of [
      [ids.maxi, 0, 5, "Bester Biergarten der Stadt. Selbstbedienung wie's sein soll."],
      [ids.vroni, 1, 4, "Toller Blick, Preise okay."],
      [ids.basti, 0, 4, "Immer wieder gern, am Wochenende voll."],
    ] as const) {
      const v = venues[Math.min(vi, venues.length - 1)];
      await sql`
        insert into reviews (venue_id, user_id, stars, body)
        values (${v.id}, ${uid}, ${stars}, ${body})
        on conflict (venue_id, user_id) do nothing
      `;
    }

    // a live promo on a verified venue (today, all week, generous window)
    const promoVenue = venues[0];
    const existingPromo = await sql`select id from promos where venue_id = ${promoVenue.id}`;
    if (!existingPromo.length) {
      await sql`
        insert into promos (venue_id, title, description, item, promo_price_cents,
                            days_of_week, start_time, end_time, is_active)
        values (${promoVenue.id}, 'Happy Hour: Helles 3,90 €',
                'Jeden Tag von 14–20 Uhr', 'helles_05', 390,
                '{1,2,3,4,5,6,7}', '14:00', '20:00', true)
      `;
      console.log(`demo promo on ${promoVenue.name}`);
    }

    // approve maxi as owner of the promo venue for the B2B demo
    await sql`
      insert into venue_claims (venue_id, user_id, status, evidence)
      values (${promoVenue.id}, ${ids.maxi}, 'approved', 'Demo-Wirt')
      on conflict (venue_id, user_id) do update set status = 'approved'
    `;

    // dm with a couple of messages
    const [ua, ub] = pair(ids.maxi, ids.vroni);
    const dmKey = `${ua}:${ub}`;
    const conv = await sql`
      insert into conversations (is_group, dm_key, created_by)
      values (false, ${dmKey}, ${ids.maxi})
      on conflict (dm_key) do update set dm_key = excluded.dm_key
      returning id
    `;
    const convId = conv[0].id;
    await sql`
      insert into conversation_members (conversation_id, user_id)
      values (${convId}, ${ids.maxi}), (${convId}, ${ids.vroni})
      on conflict do nothing
    `;
    const msgs = await sql`select count(*)::int as n from messages where conversation_id = ${convId}`;
    if (!msgs[0].n) {
      await sql`
        insert into messages (conversation_id, sender_id, body, created_at) values
        (${convId}, ${ids.vroni}, 'Bin am großen Tisch hinten links 🍻', ${new Date(Date.now() - 50 * 60000)}),
        (${convId}, ${ids.maxi}, 'Top, bin in 10 Min da. Bestellst mir a Helles?', ${new Date(Date.now() - 45 * 60000)}),
        (${convId}, ${ids.vroni}, 'Steht schon da 😄', ${new Date(Date.now() - 40 * 60000)})
      `;
    }
  }
  console.log("demo done. Logins: maxi/vroni/basti/resi @demo.prost.local · prost-demo-2026");
}

async function main() {
  const hasPolygons = await seedStadtteile();
  await seedVenues(hasPolygons);
  const enriched = await enrich();
  await seedPriceReports(enriched);
  if (process.argv.includes("--demo")) await seedDemo();
  await sql.end();
  console.log("✅ seed complete");
}

main().catch((e) => {
  console.error(e);
  process.exit(1);
});
