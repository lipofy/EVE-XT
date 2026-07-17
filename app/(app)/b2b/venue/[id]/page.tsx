"use client";

import { use, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { supabaseBrowser } from "@/lib/supabase/client";
import { NavHeader } from "@/components/ios/NavHeader";
import { Input } from "@/components/ios/Input";
import { Button } from "@/components/ios/Button";
import { Pill } from "@/components/ios/misc";
import { euro } from "@/lib/format";

const ITEMS = [
  { id: "helles_05", label: "Helles 0,5 l" },
  { id: "aperol_spritz", label: "Aperol Spritz" },
  { id: "radler_05", label: "Radler 0,5 l" },
  { id: "spezi", label: "Spezi" },
] as const;

const DAYS = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"];

export default function B2BVenuePage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = use(params);
  const supabase = supabaseBrowser();
  const qc = useQueryClient();
  // user edits overlay the loaded prices — no state sync needed
  const [priceEdits, setPriceEdits] = useState<Record<string, string>>({});
  const [saved, setSaved] = useState(false);
  const [busy, setBusy] = useState(false);

  // promo form
  const [promoTitle, setPromoTitle] = useState("");
  const [promoItem, setPromoItem] = useState("helles_05");
  const [promoPrice, setPromoPrice] = useState("");
  const [promoDays, setPromoDays] = useState<number[]>([1, 2, 3, 4, 5]);
  const [promoStart, setPromoStart] = useState("16:00");
  const [promoEnd, setPromoEnd] = useState("19:00");

  const { data: venue } = useQuery({
    queryKey: ["b2b-venue", id],
    queryFn: async () => {
      const { data } = await supabase.from("venues").select("*").eq("id", id).single();
      return data;
    },
  });

  const { data: currentPrices } = useQuery({
    queryKey: ["b2b-prices", id],
    queryFn: async () => {
      const { data } = await supabase
        .from("venue_prices")
        .select("*")
        .eq("venue_id", id);
      return data ?? [];
    },
  });

  const { data: promos } = useQuery({
    queryKey: ["b2b-promos", id],
    queryFn: async () => {
      const { data } = await supabase
        .from("promos")
        .select("*")
        .eq("venue_id", id)
        .order("created_at", { ascending: false });
      return data ?? [];
    },
  });

  const prices: Record<string, string> = {
    ...Object.fromEntries(
      (currentPrices ?? []).map((p) => [
        p.item,
        (p.price_cents / 100).toFixed(2).replace(".", ","),
      ])
    ),
    ...priceEdits,
  };

  async function savePrices() {
    setBusy(true);
    setSaved(false);
    const {
      data: { user },
    } = await supabase.auth.getUser();
    for (const item of ITEMS) {
      const raw = prices[item.id];
      if (!raw) continue;
      const cents = Math.round(parseFloat(raw.replace(",", ".")) * 100);
      if (cents >= 50 && cents <= 5000) {
        await supabase.from("venue_prices").upsert({
          venue_id: id,
          item: item.id,
          price_cents: cents,
          updated_by: user?.id,
          updated_at: new Date().toISOString(),
        });
      }
    }
    qc.invalidateQueries({ queryKey: ["b2b-prices", id] });
    qc.invalidateQueries({ queryKey: ["best-prices", id] });
    setBusy(false);
    setSaved(true);
    setTimeout(() => setSaved(false), 2500);
  }

  async function createPromo() {
    setBusy(true);
    const {
      data: { user },
    } = await supabase.auth.getUser();
    const cents = promoPrice
      ? Math.round(parseFloat(promoPrice.replace(",", ".")) * 100)
      : null;
    await supabase.from("promos").insert({
      venue_id: id,
      title: promoTitle,
      item: cents ? promoItem : null,
      promo_price_cents: cents,
      days_of_week: promoDays,
      start_time: promoStart,
      end_time: promoEnd,
      is_active: true,
      created_by: user?.id,
    });
    qc.invalidateQueries({ queryKey: ["b2b-promos", id] });
    setPromoTitle("");
    setPromoPrice("");
    setBusy(false);
  }

  async function togglePromo(promoId: string, active: boolean) {
    await supabase.from("promos").update({ is_active: !active }).eq("id", promoId);
    qc.invalidateQueries({ queryKey: ["b2b-promos", id] });
  }

  return (
    <main>
      <NavHeader back="/b2b" title={venue?.name ?? "Lokal"} />

      <div className="space-y-5 px-4 pt-4">
        <div className="rounded-2xl bg-bg-elevated p-4">
          <p className="mb-3 text-[13px] uppercase tracking-wide text-label-2">
            Offizielle Preise
          </p>
          <div className="space-y-2.5">
            {ITEMS.map((item) => (
              <div key={item.id} className="flex items-center gap-3">
                <span className="w-32 text-[15px]">{item.label}</span>
                <Input
                  inputMode="decimal"
                  placeholder="–,––"
                  value={prices[item.id] ?? ""}
                  onChange={(e) =>
                    setPriceEdits((p) => ({ ...p, [item.id]: e.target.value }))
                  }
                  className="flex-1 text-right"
                />
                <span className="text-[15px] text-label-2">€</span>
              </div>
            ))}
          </div>
          <div className="mt-3">
            <Button onClick={savePrices} disabled={busy}>
              {saved ? "✓ Gespeichert" : "Preise speichern"}
            </Button>
          </div>
          <p className="mt-2 text-[12px] text-label-2">
            Dein Preis erscheint mit dem Siegel „vom Wirt“ und in der Suche
            „günstigstes Helles“.
          </p>
        </div>

        <div className="rounded-2xl bg-bg-elevated p-4">
          <p className="mb-3 text-[13px] uppercase tracking-wide text-label-2">
            Neue Aktion („Lockangebot“)
          </p>
          <div className="space-y-2.5">
            <Input
              placeholder="z. B. Happy Hour – Helles nur 3,90 €"
              value={promoTitle}
              onChange={(e) => setPromoTitle(e.target.value)}
            />
            <div className="flex gap-2">
              <select
                value={promoItem}
                onChange={(e) => setPromoItem(e.target.value)}
                className="flex-1 rounded-[12px] bg-fill-2 px-3 py-3 text-[15px]"
              >
                {ITEMS.map((i) => (
                  <option key={i.id} value={i.id}>
                    {i.label}
                  </option>
                ))}
              </select>
              <Input
                inputMode="decimal"
                placeholder="Preis"
                value={promoPrice}
                onChange={(e) => setPromoPrice(e.target.value)}
                className="w-24 text-right"
              />
            </div>
            <div className="flex gap-1.5">
              {DAYS.map((d, i) => {
                const day = i + 1;
                const on = promoDays.includes(day);
                return (
                  <button
                    key={d}
                    onClick={() =>
                      setPromoDays((p) =>
                        on ? p.filter((x) => x !== day) : [...p, day].sort()
                      )
                    }
                    className={`flex-1 rounded-lg py-2 text-[13px] font-medium ${
                      on ? "bg-tint text-white" : "bg-fill-2 text-label-2"
                    }`}
                  >
                    {d}
                  </button>
                );
              })}
            </div>
            <div className="flex items-center gap-2">
              <Input
                type="time"
                value={promoStart}
                onChange={(e) => setPromoStart(e.target.value)}
              />
              <span className="text-label-2">bis</span>
              <Input
                type="time"
                value={promoEnd}
                onChange={(e) => setPromoEnd(e.target.value)}
              />
            </div>
            <Button onClick={createPromo} disabled={busy || promoTitle.length < 3}>
              Aktion anlegen
            </Button>
          </div>
        </div>

        {!!promos?.length && (
          <div className="rounded-2xl bg-bg-elevated p-4">
            <p className="mb-3 text-[13px] uppercase tracking-wide text-label-2">
              Meine Aktionen
            </p>
            <div className="space-y-2">
              {promos.map((p) => (
                <div key={p.id} className="flex items-center gap-3">
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-[15px] font-medium">{p.title}</p>
                    <p className="text-[12px] text-label-2">
                      {(p.days_of_week ?? [])
                        .map((d: number) => DAYS[d - 1])
                        .join(", ")}{" "}
                      · {String(p.start_time).slice(0, 5)}–
                      {String(p.end_time).slice(0, 5)}
                      {p.promo_price_cents && ` · ${euro(p.promo_price_cents)}`}
                    </p>
                  </div>
                  <button onClick={() => togglePromo(p.id, p.is_active)}>
                    <Pill tone={p.is_active ? "green" : "gray"}>
                      {p.is_active ? "Aktiv" : "Pausiert"}
                    </Pill>
                  </button>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </main>
  );
}
