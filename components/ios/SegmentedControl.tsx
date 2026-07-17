"use client";

export function SegmentedControl<T extends string>({
  options,
  value,
  onChange,
}: {
  options: { value: T; label: string }[];
  value: T;
  onChange: (v: T) => void;
}) {
  return (
    <div className="flex rounded-[10px] bg-fill-2 p-0.5">
      {options.map((o) => (
        <button
          key={o.value}
          onClick={() => onChange(o.value)}
          className={`flex-1 rounded-[8px] px-3 py-1.5 text-[13px] font-medium transition-all ${
            value === o.value
              ? "bg-bg-elevated shadow-[0_1px_4px_rgba(0,0,0,0.12)]"
              : "text-label-2"
          }`}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}
