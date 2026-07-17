"use client";

import { useState } from "react";
import Link from "next/link";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { supabaseBrowser } from "@/lib/supabase/client";
import { NavHeader, LargeTitle } from "@/components/ios/NavHeader";
import { Input, TextArea } from "@/components/ios/Input";
import { Button } from "@/components/ios/Button";
import { Sheet } from "@/components/ios/Sheet";
import { Pill } from "@/components/ios/misc";
import { CATEGORY_META } from "@/lib/format";
import { ChevronRight, Store } from "lucide-react";

export default function B2BPage() {
  const supabase = supabaseBrowser();
  const qc = useQueryClient();
  const [claimOpen, setClaimOpen] = useState(false);
  const [search, setSearch] = useState("");
  const [venueId, setVenueId] = useState<string | null>(null);
  const [venueName, setVenueName] = useState("");
  const [evidence, setEvidence] = useState("");
  const [busy, setBusy] = useState(false);

  const { data: me } = useQuery({
    queryKey: ["me"],
    queryFn: async () => (await supabase.auth.getUser()).data.user,
  });

  const { data: claims } = useQuery({
    queryKey: ["my-claims", me?.id],
    enabled: !!me,
    queryFn: async () => {
      const { data } = await supabase
        .from("venue_claims")
        .select("id,status,created_at,venues(id,name,slug,category)")
        .order("created_at", { ascending: false });
      return data ?? [];
    },
  });

  const { data: found } = useQuery({
    queryKey: ["b2b-venue-search", search],
    enabled: search.length >= 2,
    queryFn: async () => {
      const { data } = await supabase
        .from("venues")
        .select("id,name,category,address")
        .ilike("name", `%${search}%`)
        .limit(10);
      return data ?? [];
    },
  });

  async function submitClaim() {
    if (!me || !venueId) return;
    setBusy(true);
    await supabase.from("venue_claims").insert({
      venue_id: venueId,
      user_id: me.id,
      evidence,
      status: "pending",
    });
    qc.invalidateQueries({ queryKey: ["my-claims"] });
    setBusy(false);
    setClaimOpen(false);
    setVenueId(null);
    setEvidence("");
    setSearch("");
  }

  return (
    <main>
      <NavHeader back="/profile" title="Mein Lokal" />
      <LargeTitle sub="Preise & Aktionen für Gäste sichtbar machen">
        B2B
      </LargeTitle>

      <div className="space-y-4 px-4">
        <div className="rounded-2xl bg-tint/10 p-4">
          <p className="text-[15px]">
            🍺 <span className="font-semibold">Wirtinnen & Wirte:</span> Zeig
            deinen Bierpreis und lock Gäste mit Happy-Hour-Aktionen an — direkt
            auf der Karte.
          </p>
        </div>

        {!!claims?.length && (
          <div>
            <p className="mb-2 text-[13px] uppercase tracking-wide text-label-2">
              Meine Lokale
            </p>
            <div className="overflow-hidden rounded-2xl bg-bg-elevated [&>*+*]:border-t [&>*+*]:border-separator/50">
              {claims.map((c) => {
                const inner = (
                  <div className="pressable flex w-full items-center gap-3 px-4 py-3">
                    <span className="text-2xl">
                      {CATEGORY_META[c.venues?.category ?? ""]?.emoji ?? "🏠"}
                    </span>
                    <div className="min-w-0 flex-1 text-left">
                      <p className="truncate text-[16px] font-medium">
                        {c.venues?.name}
                      </p>
                      <div className="mt-0.5">
                        {c.status === "approved" && <Pill tone="green">Freigegeben</Pill>}
                        {c.status === "pending" && <Pill tone="orange">Wird geprüft…</Pill>}
                        {c.status === "rejected" && <Pill tone="red">Abgelehnt</Pill>}
                      </div>
                    </div>
                    {c.status === "approved" && (
                      <ChevronRight size={18} className="text-label-3" />
                    )}
                  </div>
                );
                return c.status === "approved" ? (
                  <Link key={c.id} href={`/b2b/venue/${c.venues?.id}`}>
                    {inner}
                  </Link>
                ) : (
                  <div key={c.id}>{inner}</div>
                );
              })}
            </div>
          </div>
        )}

        <Button variant="tinted" onClick={() => setClaimOpen(true)}>
          <span className="flex items-center justify-center gap-2">
            <Store size={18} /> Lokal beanspruchen
          </span>
        </Button>

        <p className="text-[13px] text-label-2">
          Nach der Prüfung (i. d. R. 1–2 Tage) kannst du Preise und Aktionen
          selbst pflegen. Deine Einträge erscheinen mit dem Siegel „vom Wirt“.
        </p>
      </div>

      <Sheet open={claimOpen} onClose={() => setClaimOpen(false)} title="Lokal beanspruchen">
        <div className="space-y-3 px-4">
          {!venueId ? (
            <>
              <Input
                placeholder="Lokal suchen…"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
              <div className="overflow-hidden rounded-2xl bg-fill-2 [&>*+*]:border-t [&>*+*]:border-separator/50">
                {found?.map((v) => (
                  <button
                    key={v.id}
                    onClick={() => {
                      setVenueId(v.id);
                      setVenueName(v.name);
                    }}
                    className="pressable flex w-full items-center gap-2 px-4 py-3 text-left"
                  >
                    <span>{CATEGORY_META[v.category]?.emoji}</span>
                    <span className="min-w-0 flex-1">
                      <span className="block truncate text-[15px] font-medium">
                        {v.name}
                      </span>
                      {v.address && (
                        <span className="text-[12px] text-label-2">{v.address}</span>
                      )}
                    </span>
                  </button>
                ))}
              </div>
            </>
          ) : (
            <>
              <p className="text-[15px]">
                Du beanspruchst: <span className="font-semibold">{venueName}</span>
              </p>
              <TextArea
                rows={3}
                placeholder="Wie können wir dich verifizieren? (z. B. geschäftliche E-Mail, Telefonnummer des Lokals, Website)"
                value={evidence}
                onChange={(e) => setEvidence(e.target.value)}
              />
              <Button onClick={submitClaim} disabled={busy || evidence.length < 5}>
                Anfrage senden
              </Button>
            </>
          )}
        </div>
      </Sheet>
    </main>
  );
}
