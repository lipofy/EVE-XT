"use client";

import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { supabaseBrowser } from "@/lib/supabase/client";
import { euro } from "@/lib/format";
import { Sheet } from "@/components/ios/Sheet";
import { Button } from "@/components/ios/Button";
import { Input } from "@/components/ios/Input";
import { Pill } from "@/components/ios/misc";
import { BadgeCheck, Users } from "lucide-react";

const ITEMS = [
  { id: "helles_05", label: "Helles 0,5 l" },
  { id: "aperol_spritz", label: "Aperol Spritz" },
  { id: "radler_05", label: "Radler 0,5 l" },
  { id: "spezi", label: "Spezi" },
] as const;

export function PriceBoard({ venueId }: { venueId: string }) {
  const supabase = supabaseBrowser();
  const qc = useQueryClient();
  const [reportOpen, setReportOpen] = useState(false);
  const [item, setItem] = useState<string>("helles_05");
  const [price, setPrice] = useState("");
  const [busy, setBusy] = useState(false);

  const { data: prices } = useQuery({
    queryKey: ["best-prices", venueId],
    queryFn: async () => {
      const { data } = await supabase
        .from("venue_best_prices")
        .select("*")
        .eq("venue_id", venueId);
      return data ?? [];
    },
  });

  async function submitReport() {
    setBusy(true);
    const cents = Math.round(parseFloat(price.replace(",", ".")) * 100);
    const {
      data: { user },
    } = await supabase.auth.getUser();
    if (user && cents >= 50 && cents <= 5000) {
      await supabase.from("price_reports").insert({
        venue_id: venueId,
        item,
        price_cents: cents,
        reported_by: user.id,
      });
      qc.invalidateQueries({ queryKey: ["best-prices", venueId] });
    }
    setBusy(false);
    setReportOpen(false);
    setPrice("");
  }

  return (
    <div className="rounded-2xl bg-bg-elevated p-4">
      <div className="mb-2 flex items-center justify-between">
        <p className="text-[13px] uppercase tracking-wide text-label-2">Preise</p>
        <button
          onClick={() => setReportOpen(true)}
          className="pressable text-[14px] font-medium text-tint"
        >
          Preis melden
        </button>
      </div>

      {!prices?.length && (
        <p className="text-[14px] text-label-2">
          Noch keine Preise. Warst du da? Melde den Bierpreis!
        </p>
      )}

      <div className="grid grid-cols-2 gap-2">
        {ITEMS.filter((i) => prices?.some((p) => p.item === i.id)).map((i) => {
          const p = prices!.find((x) => x.item === i.id)!;
          return (
            <div key={i.id} className="rounded-xl bg-fill-2 p-3">
              <p className="text-[12px] text-label-2">{i.label}</p>
              <p className="text-[18px] font-bold">{euro(p.price_cents ?? 0)}</p>
              <div className="mt-1">
                {p.source === "official" ? (
                  <Pill tone="blue">
                    <BadgeCheck size={12} /> vom Wirt
                  </Pill>
                ) : (
                  <Pill>
                    <Users size={12} />
                    {p.confirmations ? `${p.confirmations}x bestätigt` : "Community"}
                  </Pill>
                )}
              </div>
            </div>
          );
        })}
      </div>

      <Sheet
        open={reportOpen}
        onClose={() => setReportOpen(false)}
        title="Preis melden"
      >
        <div className="space-y-3 px-4">
          <div className="grid grid-cols-2 gap-2">
            {ITEMS.map((i) => (
              <button
                key={i.id}
                onClick={() => setItem(i.id)}
                className={`rounded-xl bg-fill-2 p-3 text-[14px] font-medium ${
                  item === i.id ? "ring-2 ring-tint" : ""
                }`}
              >
                {i.label}
              </button>
            ))}
          </div>
          <Input
            inputMode="decimal"
            placeholder="z. B. 4,90"
            value={price}
            onChange={(e) => setPrice(e.target.value)}
          />
          <Button onClick={submitReport} disabled={busy || !price}>
            Melden
          </Button>
          <p className="pb-2 text-center text-[12px] text-label-2">
            Danke! Andere können deinen Preis bestätigen.
          </p>
        </div>
      </Sheet>
    </div>
  );
}
