"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { supabaseBrowser } from "@/lib/supabase/client";
import { Button } from "@/components/ios/Button";
import { Input } from "@/components/ios/Input";
import {
  Avatar,
  AVATAR_BG,
  AVATAR_STYLES,
  type AvatarConfig,
} from "@/components/social/Avatar";
import { Check } from "lucide-react";

export default function OnboardingPage() {
  const router = useRouter();
  const supabase = supabaseBrowser();
  const [handle, setHandle] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [config, setConfig] = useState<AvatarConfig>({
    style: "adventurer",
    seed: "prost",
    backgroundColor: [AVATAR_BG[0]],
  });
  const [available, setAvailable] = useState<boolean | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const valid = /^[a-z0-9_]{3,20}$/.test(handle);

  useEffect(() => {
    if (!valid) return;
    const t = setTimeout(async () => {
      const { data } = await supabase
        .from("profiles")
        .select("id")
        .eq("handle", handle)
        .maybeSingle();
      setAvailable(!data);
    }, 350);
    return () => clearTimeout(t);
  }, [handle, valid, supabase]);

  async function save() {
    setBusy(true);
    setError(null);
    const {
      data: { user },
    } = await supabase.auth.getUser();
    if (!user) return router.push("/login");
    const { error } = await supabase
      .from("profiles")
      .update({
        handle,
        display_name: displayName || handle,
        avatar_config: { ...config, seed: config.seed || handle },
      })
      .eq("id", user.id);
    setBusy(false);
    if (error) {
      setError(
        error.code === "23505" ? "Spitzname ist schon vergeben." : error.message
      );
    } else {
      router.push("/feed");
      router.refresh();
    }
  }

  return (
    <main className="mx-auto min-h-dvh max-w-lg px-6 pb-16 pt-8 safe-top">
      <h1 className="ios-large-title">Servus! 👋</h1>
      <p className="mt-1 text-[15px] text-label-2">
        Such dir einen Spitznamen und bau deinen Avatar.
      </p>

      <div className="mt-8 flex justify-center">
        <Avatar config={{ ...config, seed: config.seed || handle || "prost" }} seed="prost" size={112} />
      </div>

      <div className="mt-6 space-y-3">
        <div className="relative">
          <Input
            placeholder="spitzname (a–z, 0–9, _)"
            value={handle}
            autoCapitalize="none"
            onChange={(e) => {
              setHandle(e.target.value.toLowerCase());
              setAvailable(null);
            }}
          />
          {available === true && (
            <Check className="absolute right-3 top-3.5 text-green" size={20} />
          )}
          {available === false && (
            <span className="absolute right-3 top-3.5 text-[13px] text-red">
              vergeben
            </span>
          )}
        </div>
        <Input
          placeholder="Anzeigename (optional)"
          value={displayName}
          onChange={(e) => setDisplayName(e.target.value)}
        />
      </div>

      <p className="mb-2 mt-6 text-[13px] uppercase tracking-wide text-label-2">
        Stil
      </p>
      <div className="grid grid-cols-3 gap-2">
        {AVATAR_STYLES.map((s) => (
          <button
            key={s.id}
            onClick={() => setConfig((c) => ({ ...c, style: s.id }))}
            className={`pressable-scale flex flex-col items-center gap-1 rounded-2xl bg-bg-elevated p-3 ${
              config.style === s.id ? "ring-2 ring-tint" : ""
            }`}
          >
            <Avatar
              config={{ ...config, style: s.id, seed: config.seed || handle || "prost" }}
              seed="prost"
              size={48}
            />
            <span className="text-[12px] text-label-2">{s.label}</span>
          </button>
        ))}
      </div>

      <p className="mb-2 mt-6 text-[13px] uppercase tracking-wide text-label-2">
        Hintergrund
      </p>
      <div className="flex gap-2">
        {AVATAR_BG.map((bg) => (
          <button
            key={bg}
            onClick={() => setConfig((c) => ({ ...c, backgroundColor: [bg] }))}
            className={`size-9 rounded-full ${
              config.backgroundColor?.[0] === bg ? "ring-2 ring-tint ring-offset-2" : ""
            }`}
            style={{ backgroundColor: `#${bg}` }}
            aria-label={`Farbe ${bg}`}
          />
        ))}
      </div>

      <p className="mb-2 mt-6 text-[13px] uppercase tracking-wide text-label-2">
        Variante
      </p>
      <Button
        variant="plain"
        onClick={() =>
          setConfig((c) => ({ ...c, seed: Math.random().toString(36).slice(2, 10) }))
        }
      >
        🎲 Neu würfeln
      </Button>

      <div className="mt-8">
        <Button onClick={save} disabled={!valid || available === false || busy}>
          Los geht&apos;s
        </Button>
        {error && <p className="mt-3 text-center text-[14px] text-red">{error}</p>}
      </div>
    </main>
  );
}
