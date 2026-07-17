"use client";

import Link from "next/link";
import { Avatar, type AvatarConfig } from "@/components/social/Avatar";
import { Card } from "@/components/ios/Card";
import { Pill } from "@/components/ios/misc";
import { KIND_META, CATEGORY_META, timeAgo } from "@/lib/format";
import { supabaseBrowser } from "@/lib/supabase/client";
import { MapPin } from "lucide-react";

export type FeedCheckin = {
  id: string;
  kind: string;
  note: string | null;
  photo_path: string | null;
  visibility: string;
  created_at: string;
  profiles: {
    handle: string;
    display_name: string | null;
    avatar_config: AvatarConfig | null;
  } | null;
  venues: { name: string; slug: string; category: string } | null;
};

export function FeedItem({ c }: { c: FeedCheckin }) {
  const kind = KIND_META[c.kind] ?? KIND_META.other;
  const cat = c.venues ? CATEGORY_META[c.venues.category] : null;
  const photoUrl = c.photo_path
    ? supabaseBrowser().storage.from("checkin-photos").getPublicUrl(c.photo_path)
        .data.publicUrl
    : null;

  return (
    <Card className="p-3.5">
      <div className="flex items-start gap-3">
        <Link href={`/profile/${c.profiles?.handle}`}>
          <Avatar
            config={c.profiles?.avatar_config}
            seed={c.profiles?.handle ?? "?"}
            size={44}
          />
        </Link>
        <div className="min-w-0 flex-1">
          <p className="text-[15px] leading-snug">
            <Link
              href={`/profile/${c.profiles?.handle}`}
              className="font-semibold"
            >
              {c.profiles?.display_name || c.profiles?.handle}
            </Link>{" "}
            <span className="text-label-2">{kind.verb}</span>
          </p>
          {c.venues && (
            <Link
              href={`/venue/${c.venues.slug}`}
              className="mt-0.5 flex items-center gap-1 text-[14px] font-medium text-tint"
            >
              <MapPin size={13} />
              {c.venues.name}
              {cat && <span className="text-label-3">· {cat.label}</span>}
            </Link>
          )}
          {c.note && <p className="mt-1.5 text-[15px]">{c.note}</p>}
          {photoUrl && (
            // eslint-disable-next-line @next/next/no-img-element
            <img
              src={photoUrl}
              alt=""
              className="mt-2 max-h-72 w-full rounded-xl object-cover"
              loading="lazy"
            />
          )}
          <div className="mt-1.5 flex items-center gap-2">
            <span className="text-[12px] text-label-3">
              {timeAgo(c.created_at)}
            </span>
            <span className="text-lg leading-none">{kind.emoji}</span>
            {c.kind === "water" && <Pill tone="blue">Zwischen-Wasser 💪</Pill>}
          </div>
        </div>
      </div>
    </Card>
  );
}
