"use client";

import { useMemo } from "react";
import { createAvatar } from "@dicebear/core";
import * as collection from "@dicebear/collection";

export type AvatarConfig = {
  style?: string;
  seed?: string;
  backgroundColor?: string[];
};

export const AVATAR_STYLES = [
  { id: "adventurer", label: "Abenteurer" },
  { id: "bigSmile", label: "Grinser" },
  { id: "funEmoji", label: "Emoji" },
  { id: "openPeeps", label: "Peeps" },
  { id: "thumbs", label: "Daumen" },
  { id: "bottts", label: "Robo" },
] as const;

export const AVATAR_BG = [
  "fde68a", "bfdbfe", "bbf7d0", "fecaca", "e9d5ff", "fbcfe8", "e5e7eb",
];

export function avatarSvg(config: AvatarConfig | null | undefined, fallbackSeed: string) {
  const styleId = (config?.style ?? "adventurer") as keyof typeof collection;
  const style = (collection[styleId] ??
    collection.adventurer) as Parameters<typeof createAvatar>[0];
  return createAvatar(style, {
    seed: config?.seed || fallbackSeed,
    backgroundColor: config?.backgroundColor ?? ["fde68a"],
    radius: 50,
  }).toString();
}

export function Avatar({
  config,
  seed,
  size = 40,
  className = "",
}: {
  config?: AvatarConfig | null;
  seed: string; // fallback seed, usually handle or user id
  size?: number;
  className?: string;
}) {
  const svg = useMemo(() => avatarSvg(config, seed), [config, seed]);
  return (
    <span
      className={`inline-block shrink-0 overflow-hidden rounded-full [&_svg]:h-full [&_svg]:w-full ${className}`}
      style={{ width: size, height: size }}
      dangerouslySetInnerHTML={{ __html: svg }}
    />
  );
}
