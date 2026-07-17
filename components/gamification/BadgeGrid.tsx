"use client";

import { useState } from "react";
import { Sheet } from "@/components/ios/Sheet";

export type BadgeInfo = {
  id: string;
  name_de: string;
  description_de: string;
  icon: string;
  xp_reward: number;
  tier: number;
  earned: boolean;
  awarded_at?: string | null;
};

export function BadgeGrid({ badges }: { badges: BadgeInfo[] }) {
  const [selected, setSelected] = useState<BadgeInfo | null>(null);
  const earned = badges.filter((b) => b.earned);
  const locked = badges.filter((b) => !b.earned);

  return (
    <>
      <div className="grid grid-cols-4 gap-2">
        {[...earned, ...locked].map((b) => (
          <button
            key={b.id}
            onClick={() => setSelected(b)}
            className={`pressable-scale flex flex-col items-center gap-1 rounded-2xl bg-bg-elevated p-2.5 ${
              b.earned ? "" : "opacity-35 grayscale"
            }`}
          >
            <span className="text-[28px] leading-none">{b.icon}</span>
            <span className="line-clamp-1 text-[10px] font-medium text-label-2">
              {b.name_de}
            </span>
          </button>
        ))}
      </div>

      <Sheet open={!!selected} onClose={() => setSelected(null)}>
        {selected && (
          <div className="px-6 pb-4 text-center">
            <div className={`text-6xl ${selected.earned ? "" : "opacity-40 grayscale"}`}>
              {selected.icon}
            </div>
            <h3 className="mt-2 text-[20px] font-bold">{selected.name_de}</h3>
            <p className="mt-1 text-[15px] text-label-2">
              {selected.description_de}
            </p>
            <p className="mt-2 text-[13px] font-semibold text-amber">
              +{selected.xp_reward} XP
            </p>
            {!selected.earned && (
              <p className="mt-2 text-[13px] text-label-3">Noch nicht freigeschaltet</p>
            )}
          </div>
        )}
      </Sheet>
    </>
  );
}
