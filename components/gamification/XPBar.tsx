import { levelProgress, levelTitle } from "@/lib/xp";

export function XPBar({ xp }: { xp: number }) {
  const p = levelProgress(xp);
  return (
    <div>
      <div className="mb-1 flex items-baseline justify-between">
        <span className="text-[14px] font-semibold">
          Level {p.level} · {levelTitle(p.level)}
        </span>
        <span className="text-[12px] text-label-2">
          {xp} / {p.next} XP
        </span>
      </div>
      <div className="h-2.5 overflow-hidden rounded-full bg-fill-2">
        <div
          className="h-full rounded-full bg-gradient-to-r from-amber to-orange transition-all"
          style={{ width: `${p.pct}%` }}
        />
      </div>
    </div>
  );
}
