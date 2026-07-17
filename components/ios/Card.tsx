export function Card({
  children,
  className = "",
  onClick,
}: {
  children: React.ReactNode;
  className?: string;
  onClick?: () => void;
}) {
  const Tag = onClick ? "button" : "div";
  return (
    <Tag
      onClick={onClick}
      className={`block w-full rounded-2xl bg-bg-elevated text-left shadow-[0_1px_2px_rgba(0,0,0,0.04)] ${
        onClick ? "pressable-scale" : ""
      } ${className}`}
    >
      {children}
    </Tag>
  );
}
