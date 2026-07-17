import { ChevronRight } from "lucide-react";

export function ListGroup({
  header,
  footer,
  children,
}: {
  header?: React.ReactNode;
  footer?: React.ReactNode;
  children: React.ReactNode;
}) {
  return (
    <section className="px-4 pt-6 first:pt-2">
      {header && (
        <h2 className="mb-1.5 px-4 text-[13px] font-normal uppercase tracking-wide text-label-2">
          {header}
        </h2>
      )}
      <div className="overflow-hidden rounded-2xl bg-bg-elevated [&>*+*]:border-t [&>*+*]:border-separator/50">
        {children}
      </div>
      {footer && (
        <p className="mt-1.5 px-4 text-[13px] text-label-2">{footer}</p>
      )}
    </section>
  );
}

export function ListItem({
  icon,
  title,
  subtitle,
  value,
  chevron,
  onClick,
  destructive,
}: {
  icon?: React.ReactNode;
  title: React.ReactNode;
  subtitle?: React.ReactNode;
  value?: React.ReactNode;
  chevron?: boolean;
  onClick?: () => void;
  destructive?: boolean;
}) {
  const Tag = onClick ? "button" : "div";
  return (
    <Tag
      onClick={onClick}
      className={`flex w-full items-center gap-3 px-4 py-2.5 text-left ${
        onClick ? "pressable" : ""
      }`}
    >
      {icon && <div className="flex w-8 shrink-0 justify-center">{icon}</div>}
      <div className="min-w-0 flex-1">
        <div
          className={`truncate text-[17px] ${destructive ? "text-red" : ""}`}
        >
          {title}
        </div>
        {subtitle && (
          <div className="truncate text-[14px] text-label-2">{subtitle}</div>
        )}
      </div>
      {value && <div className="shrink-0 text-[16px] text-label-2">{value}</div>}
      {chevron && (
        <ChevronRight size={18} className="shrink-0 text-label-3" />
      )}
    </Tag>
  );
}
