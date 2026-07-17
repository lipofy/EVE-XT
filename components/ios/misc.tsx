export function Spinner({ className = "" }: { className?: string }) {
  return (
    <div
      className={`size-6 animate-spin rounded-full border-2 border-fill border-t-label-2 ${className}`}
      role="status"
      aria-label="Lädt"
    />
  );
}

export function Pill({
  children,
  tone = "gray",
  className = "",
}: {
  children: React.ReactNode;
  tone?: "gray" | "green" | "orange" | "amber" | "red" | "blue" | "pink";
  className?: string;
}) {
  const tones = {
    gray: "bg-fill-2 text-label-2",
    green: "bg-green/15 text-green",
    orange: "bg-orange/15 text-orange",
    amber: "bg-amber/15 text-amber",
    red: "bg-red/12 text-red",
    blue: "bg-tint/12 text-tint",
    pink: "bg-pink/12 text-pink",
  }[tone];
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-[12px] font-semibold ${tones} ${className}`}
    >
      {children}
    </span>
  );
}

export function EmptyState({
  icon,
  title,
  text,
  action,
}: {
  icon?: React.ReactNode;
  title: string;
  text?: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="flex flex-col items-center px-8 py-16 text-center">
      {icon && <div className="mb-3 text-label-3">{icon}</div>}
      <p className="text-[17px] font-semibold">{title}</p>
      {text && <p className="mt-1 text-[15px] text-label-2">{text}</p>}
      {action && <div className="mt-5 w-full max-w-60">{action}</div>}
    </div>
  );
}
