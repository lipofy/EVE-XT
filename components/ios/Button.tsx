export function Button({
  children,
  onClick,
  variant = "filled",
  disabled,
  type = "button",
  className = "",
}: {
  children: React.ReactNode;
  onClick?: () => void;
  variant?: "filled" | "tinted" | "plain" | "destructive";
  disabled?: boolean;
  type?: "button" | "submit";
  className?: string;
}) {
  const styles = {
    filled: "bg-tint text-white",
    tinted: "bg-tint/15 text-tint",
    plain: "bg-fill-2 text-label",
    destructive: "bg-red/12 text-red",
  }[variant];
  return (
    <button
      type={type}
      onClick={onClick}
      disabled={disabled}
      className={`pressable-scale w-full rounded-[14px] px-4 py-3.5 text-[17px] font-semibold disabled:opacity-40 ${styles} ${className}`}
    >
      {children}
    </button>
  );
}
