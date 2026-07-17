"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Beer, MapPin, MessagesSquare, Newspaper, UserCircle } from "lucide-react";

const TABS = [
  { href: "/feed", label: "Feed", Icon: Newspaper },
  { href: "/map", label: "Karte", Icon: MapPin },
  { href: "/checkin", label: "Check-in", Icon: Beer, center: true },
  { href: "/chat", label: "Chats", Icon: MessagesSquare },
  { href: "/profile", label: "Profil", Icon: UserCircle },
] as const;

export function TabBar() {
  const pathname = usePathname();
  // inside a conversation the composer owns the bottom edge (like iMessage)
  if (/^\/chat\/.+/.test(pathname)) return null;
  return (
    <nav className="ios-material fixed inset-x-0 bottom-0 z-40 border-t border-separator/60">
      <div className="mx-auto flex max-w-lg items-stretch justify-around pb-[max(env(safe-area-inset-bottom),8px)] pt-1.5">
        {TABS.map(({ href, label, Icon, ...t }) => {
          const active = pathname === href || pathname.startsWith(href + "/");
          const center = "center" in t && t.center;
          return (
            <Link
              key={href}
              href={href}
              className={`flex w-16 flex-col items-center gap-0.5 ${
                center ? "-mt-4" : ""
              }`}
            >
              {center ? (
                <span className="pressable-scale flex size-12 items-center justify-center rounded-full bg-amber text-white shadow-lg shadow-amber/30">
                  <Icon size={26} strokeWidth={2.2} />
                </span>
              ) : (
                <Icon
                  size={26}
                  strokeWidth={active ? 2.4 : 1.8}
                  className={active ? "text-tint" : "text-label-2"}
                />
              )}
              <span
                className={`text-[10px] ${
                  active && !center ? "font-semibold text-tint" : "text-label-2"
                }`}
              >
                {label}
              </span>
            </Link>
          );
        })}
      </div>
    </nav>
  );
}
