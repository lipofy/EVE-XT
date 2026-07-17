# 🍻 Prost München

Social Check-in-App für Münchner Lokale im Apple-Design — Biergärten, Bars,
Freunde, Sonnenstand und das günstigste Helle der Stadt.

**Web-App (PWA)**: läuft im Browser, fühlt sich auf dem iPhone-Homescreen wie
eine native App an (iOS-Tab-Bar, Blur-Header, Sheets, Dark Mode).

## Features

| Bereich | Was drin ist |
|---|---|
| ✅ Check-ins | „Beer with me“-Prinzip inkl. **Zwischen-Wasser** (Bonus-XP 💧), Foto, Sichtbarkeit Freunde/öffentlich, max. 1×/Lokal/20 min |
| 👥 Freunde | Anfragen per Spitzname, „**Wo sind meine Freunde gerade?**“ (Karte + Liste, letzte 2 h) |
| 💬 Chat | 1:1 & Gruppen („Stammtisch“), Bild-Sharing (privater Bucket, signierte URLs), Unread-Badges, Realtime |
| ☀️ Sonnenstand | suncalc je Lokal: „Terrasse noch ~2,5 Std. in der Sonne“ (Terrassen-Ausrichtung + Horizont der Top-Lokale manuell gepflegt) |
| 🌦️ Wetter | Open-Meteo mit Grid-Cache (ganz München = 4 Zellen, 1 h TTL) → „Biergarten-Wetter ✓“ |
| ⭐ Bewertungen | 1–5 Sterne + Text je Lokal, eine je Nutzer:in |
| 💶 Preise | Offiziell vom Wirt (B2B) **oder** Community-Meldungen mit Bestätigungen → „günstigstes Helles“ |
| 🔥 Busy | „Wo ist gerade viel los?“ — Check-ins der letzten 2 h als Puls auf der Karte (nur Aggregate, keine Namen) |
| 🏅 Gamification | 24 Badges (Stadtteile, Biergärten, Streaks, Zwischen-Wasser, …), XP + Level („Maß-Meister“), Badge-Toasts via Realtime |
| 🧑‍🎨 Avatare | DiceBear-Baukasten im Onboarding (Stil, Farbe, Würfeln) — kein Foto nötig |
| 🏪 B2B | Wirte beanspruchen ihr Lokal, pflegen Preise („Siegel: vom Wirt“) & Happy-Hour-Aktionen („Lockangebot“-Ring auf der Karte) |

Seed: **290 echte Münchner Lokale** aus OpenStreetMap (89 Biergärten!) mit
Stadtteil-Zuordnung. Lokal-Daten © OpenStreetMap-Mitwirkende (ODbL).

## Stack

Next.js 16 (App Router) · Tailwind 4 · Supabase (Postgres + PostGIS, Auth,
Realtime, Storage) · MapLibre GL (OpenFreeMap-Tiles, offline-Fallback) ·
suncalc · Open-Meteo · DiceBear · framer-motion · Playwright · vitest

Die komplette Business-Logik (XP, Badges, Streaks, Rate-Limits) läuft als
transaktionale Postgres-Trigger — kein Badge geht verloren, egal woher der
Check-in kommt. Jede Tabelle hat RLS (getestet in `supabase/tests/rls.sql`).

## Entwicklung

```bash
npm install
npx supabase start                 # lokaler Stack (Docker)
# .env.local anlegen: URL + Keys aus `npx supabase status`, siehe unten
npm run import:osm                 # einmalig: OSM-Import (gecacht)
npm run seed -- --demo             # Lokale + Demo-User (maxi/vroni/basti/resi)
npm run dev                        # http://localhost:3000
```

`.env.local`:

```
NEXT_PUBLIC_SUPABASE_URL=http://127.0.0.1:54321
NEXT_PUBLIC_SUPABASE_ANON_KEY=<anon key aus supabase status>
SUPABASE_SERVICE_ROLE_KEY=<service key aus supabase status>
DATABASE_URL=postgresql://postgres:postgres@127.0.0.1:54322/postgres
NEXT_PUBLIC_DEMO=1                 # zeigt Demo-Login-Buttons
```

Demo-Logins (Passwort `prost-demo-2026`): `maxi` `vroni` `basti` `resi`
— maxi ist zusätzlich freigegebener Wirt eines Biergartens (B2B-Demo).

### Tests

```bash
npm run test:unit                  # Sonnenstand-Berechnung (vitest)
npm run test:e2e                   # Playwright, iPhone-Viewport, Screenshots
npm run test:rls                   # Row-Level-Security-Smoke-Tests
```

Screenshots landen in `e2e/__screenshots__/`.

### Cloud-Deployment (Supabase + Vercel)

1. Supabase-Projekt anlegen (Region `eu-central-1` für DSGVO).
2. `npx supabase link --project-ref <ref>` und `npx supabase db push`
   (alle Migrationen in `supabase/migrations/` sind idempotent aufgebaut).
3. Seed gegen die Cloud: `DATABASE_URL=<pooler-url> npm run seed`.
4. App deployen (Vercel), Env-Variablen wie oben mit den Cloud-Keys.
5. In Supabase Auth „Email OTP“ aktivieren; SMTP konfigurieren.

## Roadmap-Ideen (Datenmodell vorbereitet)

„Wer gibt einen aus?“-Runden · Biergarten-Alarm (Push bei Traumwetter) ·
Stammtisch-Planer im Gruppenchat · Stadtteil-Leaderboards („König von
Haidhausen“) · „Maß-o-Meter“ Helles-Preisindex als öffentliche Seite ·
Biermarken-Branding je Lokal (Logos folgen).
