"use client";

import { useRouter } from "next/navigation";
import { ChevronLeft } from "lucide-react";

export function NavHeader({
  title,
  back,
  right,
  transparent,
}: {
  title?: React.ReactNode;
  back?: boolean | string;
  right?: React.ReactNode;
  transparent?: boolean;
}) {
  const router = useRouter();
  return (
    <header
      className={`sticky top-0 z-40 safe-top ${
        transparent ? "" : "ios-material border-b border-separator/60"
      }`}
    >
      <div className="relative flex h-12 items-center px-2">
        <div className="flex min-w-0 flex-1 items-center">
          {back && (
            <button
              onClick={() =>
                typeof back === "string" ? router.push(back) : router.back()
              }
              className="pressable flex items-center gap-0.5 py-1 pr-2 text-[17px] text-tint"
              aria-label="Zurück"
            >
              <ChevronLeft size={26} strokeWidth={2.4} className="-ml-1" />
              <span className="hidden min-[380px]:inline">Zurück</span>
            </button>
          )}
        </div>
        {title && (
          <div className="pointer-events-none absolute inset-x-0 mx-auto max-w-[60%] truncate text-center text-[17px] font-semibold">
            {title}
          </div>
        )}
        <div className="flex flex-1 items-center justify-end gap-1 pr-1">
          {right}
        </div>
      </div>
    </header>
  );
}

export function LargeTitle({
  children,
  sub,
  right,
}: {
  children: React.ReactNode;
  sub?: React.ReactNode;
  right?: React.ReactNode;
}) {
  return (
    <div className="flex items-end justify-between px-4 pb-2 pt-3">
      <div>
        <h1 className="ios-large-title">{children}</h1>
        {sub && <p className="mt-0.5 text-[15px] text-label-2">{sub}</p>}
      </div>
      {right}
    </div>
  );
}
