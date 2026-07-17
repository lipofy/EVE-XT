"use client";

import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { supabaseBrowser } from "@/lib/supabase/client";
import { Avatar, type AvatarConfig } from "@/components/social/Avatar";
import { Sheet } from "@/components/ios/Sheet";
import { Button } from "@/components/ios/Button";
import { TextArea } from "@/components/ios/Input";
import { timeAgo } from "@/lib/format";
import { Star } from "lucide-react";

function Stars({
  value,
  onChange,
  size = 16,
}: {
  value: number;
  onChange?: (v: number) => void;
  size?: number;
}) {
  return (
    <div className="flex gap-0.5">
      {[1, 2, 3, 4, 5].map((i) => (
        <button
          key={i}
          type="button"
          disabled={!onChange}
          onClick={() => onChange?.(i)}
          className={onChange ? "pressable-scale" : "cursor-default"}
        >
          <Star
            size={size}
            className={i <= value ? "fill-yellow text-yellow" : "text-label-3"}
          />
        </button>
      ))}
    </div>
  );
}

export function ReviewSection({ venueId }: { venueId: string }) {
  const supabase = supabaseBrowser();
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const [stars, setStars] = useState(4);
  const [body, setBody] = useState("");
  const [busy, setBusy] = useState(false);

  const { data: reviews } = useQuery({
    queryKey: ["reviews", venueId],
    queryFn: async () => {
      const { data } = await supabase
        .from("reviews")
        .select("id,stars,body,created_at,profiles(handle,display_name,avatar_config)")
        .eq("venue_id", venueId)
        .order("created_at", { ascending: false })
        .limit(20);
      return data ?? [];
    },
  });

  const avg =
    reviews?.length
      ? reviews.reduce((s, r) => s + r.stars, 0) / reviews.length
      : null;

  async function submit() {
    setBusy(true);
    const {
      data: { user },
    } = await supabase.auth.getUser();
    if (user) {
      await supabase.from("reviews").upsert(
        {
          venue_id: venueId,
          user_id: user.id,
          stars,
          body: body || null,
        },
        { onConflict: "venue_id,user_id" }
      );
      qc.invalidateQueries({ queryKey: ["reviews", venueId] });
    }
    setBusy(false);
    setOpen(false);
    setBody("");
  }

  return (
    <div className="rounded-2xl bg-bg-elevated p-4">
      <div className="mb-2 flex items-center justify-between">
        <p className="text-[13px] uppercase tracking-wide text-label-2">
          Bewertungen
          {avg !== null && (
            <span className="ml-2 font-semibold normal-case text-label">
              ★ {avg.toFixed(1).replace(".", ",")} ({reviews!.length})
            </span>
          )}
        </p>
        <button
          onClick={() => setOpen(true)}
          className="pressable text-[14px] font-medium text-tint"
        >
          Bewerten
        </button>
      </div>

      {!reviews?.length && (
        <p className="text-[14px] text-label-2">Noch keine Bewertungen.</p>
      )}

      <div className="space-y-3">
        {reviews?.map((r) => (
          <div key={r.id} className="flex gap-2.5">
            <Avatar
              config={r.profiles?.avatar_config as AvatarConfig}
              seed={r.profiles?.handle ?? "?"}
              size={32}
            />
            <div className="min-w-0 flex-1">
              <div className="flex items-center gap-2">
                <span className="text-[14px] font-semibold">
                  {r.profiles?.display_name || r.profiles?.handle}
                </span>
                <Stars value={r.stars} size={12} />
                <span className="text-[12px] text-label-3">
                  {timeAgo(r.created_at)}
                </span>
              </div>
              {r.body && <p className="mt-0.5 text-[14px]">{r.body}</p>}
            </div>
          </div>
        ))}
      </div>

      <Sheet open={open} onClose={() => setOpen(false)} title="Lokal bewerten">
        <div className="space-y-4 px-4">
          <div className="flex justify-center">
            <Stars value={stars} onChange={setStars} size={32} />
          </div>
          <TextArea
            rows={3}
            placeholder="Wie war's? (optional)"
            value={body}
            maxLength={1000}
            onChange={(e) => setBody(e.target.value)}
          />
          <Button onClick={submit} disabled={busy}>
            Abschicken
          </Button>
        </div>
      </Sheet>
    </div>
  );
}
