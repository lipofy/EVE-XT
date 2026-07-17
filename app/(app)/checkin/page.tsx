"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import imageCompression from "browser-image-compression";
import { supabaseBrowser } from "@/lib/supabase/client";
import { LargeTitle } from "@/components/ios/NavHeader";
import { Button } from "@/components/ios/Button";
import { Input, TextArea } from "@/components/ios/Input";
import { SegmentedControl } from "@/components/ios/SegmentedControl";
import { Spinner } from "@/components/ios/misc";
import { KIND_META, CATEGORY_META, distanceLabel } from "@/lib/format";
import { Camera, Check, X } from "lucide-react";

// Marienplatz fallback when geolocation is unavailable
const FALLBACK = { lat: 48.1374, lng: 11.5755 };

type NearVenue = {
  id: string;
  slug: string;
  name: string;
  category: string;
  distance_m: number;
};

export default function CheckinPage() {
  const supabase = supabaseBrowser();
  const router = useRouter();
  const [pos, setPos] = useState(FALLBACK);
  const [search, setSearch] = useState("");
  const [venue, setVenue] = useState<NearVenue | null>(null);
  const [kind, setKind] = useState("beer");
  const [note, setNote] = useState("");
  const [visibility, setVisibility] = useState<"friends" | "public">("friends");
  const [photo, setPhoto] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    navigator.geolocation?.getCurrentPosition(
      (p) => setPos({ lat: p.coords.latitude, lng: p.coords.longitude }),
      () => {},
      { timeout: 4000 }
    );
  }, []);

  const { data: nearby, isLoading } = useQuery({
    queryKey: ["near", pos.lat.toFixed(3), pos.lng.toFixed(3)],
    queryFn: async () => {
      const { data, error } = await supabase.rpc("venues_near", {
        p_lat: pos.lat,
        p_lng: pos.lng,
        p_limit: 40,
      });
      if (error) throw error;
      return data as NearVenue[];
    },
  });

  const { data: searched } = useQuery({
    queryKey: ["venue-search", search],
    enabled: search.length >= 2,
    queryFn: async () => {
      const { data } = await supabase
        .from("venues")
        .select("id,slug,name,category")
        .ilike("name", `%${search}%`)
        .limit(15);
      return (data ?? []).map((v) => ({ ...v, distance_m: NaN }) as NearVenue);
    },
  });

  const list = search.length >= 2 ? (searched ?? []) : (nearby ?? []);

  async function submit() {
    if (!venue) return;
    setBusy(true);
    setError(null);
    try {
      const {
        data: { user },
      } = await supabase.auth.getUser();
      if (!user) throw new Error("Nicht angemeldet");

      let photo_path: string | null = null;
      if (photo) {
        const compressed = await imageCompression(photo, {
          maxWidthOrHeight: 1280,
          maxSizeMB: 0.7,
          fileType: "image/webp",
        });
        photo_path = `${user.id}/${Date.now()}.webp`;
        const { error: upErr } = await supabase.storage
          .from("checkin-photos")
          .upload(photo_path, compressed, { contentType: "image/webp" });
        if (upErr) throw upErr;
      }

      const { error: insErr } = await supabase.from("checkins").insert({
        user_id: user.id,
        venue_id: venue.id,
        kind,
        note: note || null,
        photo_path,
        visibility,
      });
      if (insErr) throw insErr;
      router.push("/feed");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Check-in fehlgeschlagen");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main>
      <div className="ios-material sticky top-0 z-30 safe-top">
        <LargeTitle sub="Wo bist du gerade?">Check-in</LargeTitle>
      </div>

      <div className="space-y-4 px-4 pt-3">
        {!venue ? (
          <>
            <Input
              placeholder="Lokal suchen…"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
            <div className="overflow-hidden rounded-2xl bg-bg-elevated [&>*+*]:border-t [&>*+*]:border-separator/50">
              {isLoading && (
                <div className="flex justify-center py-10">
                  <Spinner />
                </div>
              )}
              {list.map((v) => {
                const cat = CATEGORY_META[v.category];
                return (
                  <button
                    key={v.id}
                    onClick={() => setVenue(v)}
                    className="pressable flex w-full items-center gap-3 px-4 py-3 text-left"
                  >
                    <span className="text-2xl">{cat?.emoji}</span>
                    <span className="min-w-0 flex-1">
                      <span className="block truncate text-[16px] font-medium">
                        {v.name}
                      </span>
                      <span className="text-[13px] text-label-2">
                        {cat?.label}
                        {isFinite(v.distance_m) &&
                          ` · ${distanceLabel(v.distance_m)}`}
                      </span>
                    </span>
                  </button>
                );
              })}
            </div>
          </>
        ) : (
          <>
            <div className="flex items-center justify-between rounded-2xl bg-bg-elevated p-4">
              <div>
                <p className="text-[17px] font-semibold">{venue.name}</p>
                <p className="text-[13px] text-label-2">
                  {CATEGORY_META[venue.category]?.label}
                </p>
              </div>
              <button
                onClick={() => setVenue(null)}
                className="pressable rounded-full bg-fill-2 p-1.5"
                aria-label="Lokal ändern"
              >
                <X size={18} />
              </button>
            </div>

            <div>
              <p className="mb-2 text-[13px] uppercase tracking-wide text-label-2">
                Was gibt&apos;s?
              </p>
              <div className="grid grid-cols-5 gap-2">
                {Object.entries(KIND_META).map(([k, m]) => (
                  <button
                    key={k}
                    onClick={() => setKind(k)}
                    className={`pressable-scale flex flex-col items-center gap-1 rounded-2xl bg-bg-elevated py-3 ${
                      kind === k ? "ring-2 ring-tint" : ""
                    }`}
                  >
                    <span className="text-2xl">{m.emoji}</span>
                    <span className="text-[10px] text-label-2">{m.label}</span>
                  </button>
                ))}
              </div>
              {kind === "water" && (
                <p className="mt-2 text-[13px] text-tint">
                  💪 Zwischen-Wasser! Dein Kopf dankt dir morgen – und es gibt
                  Bonus-XP.
                </p>
              )}
            </div>

            <TextArea
              rows={2}
              placeholder="Sag was dazu… (optional)"
              value={note}
              maxLength={280}
              onChange={(e) => setNote(e.target.value)}
            />

            <div className="flex items-center gap-3">
              <button
                onClick={() => fileRef.current?.click()}
                className="pressable flex items-center gap-2 rounded-xl bg-fill-2 px-4 py-2.5 text-[15px] font-medium"
              >
                {photo ? <Check size={18} className="text-green" /> : <Camera size={18} />}
                {photo ? "Foto gewählt" : "Foto"}
              </button>
              <input
                ref={fileRef}
                type="file"
                accept="image/*"
                capture="environment"
                hidden
                onChange={(e) => setPhoto(e.target.files?.[0] ?? null)}
              />
              <div className="flex-1">
                <SegmentedControl<"friends" | "public">
                  options={[
                    { value: "friends", label: "Freunde" },
                    { value: "public", label: "Öffentlich" },
                  ]}
                  value={visibility}
                  onChange={setVisibility}
                />
              </div>
            </div>

            <Button onClick={submit} disabled={busy}>
              {busy ? (
                <Spinner className="mx-auto border-white/40 border-t-white" />
              ) : (
                `Einchecken ${KIND_META[kind].emoji}`
              )}
            </Button>
            {error && <p className="text-center text-[14px] text-red">{error}</p>}
          </>
        )}
      </div>
    </main>
  );
}
