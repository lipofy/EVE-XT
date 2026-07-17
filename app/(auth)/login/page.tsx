"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { supabaseBrowser } from "@/lib/supabase/client";
import { Button } from "@/components/ios/Button";
import { Input } from "@/components/ios/Input";
import { Spinner } from "@/components/ios/misc";

const DEMO_USERS = ["maxi", "vroni", "basti", "resi"];

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function sendCode(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    const { error } = await supabaseBrowser().auth.signInWithOtp({
      email,
      options: { shouldCreateUser: true },
    });
    setBusy(false);
    if (error) setError(error.message);
    else router.push(`/verify?email=${encodeURIComponent(email)}`);
  }

  async function demoLogin(name: string) {
    setBusy(true);
    setError(null);
    const { error } = await supabaseBrowser().auth.signInWithPassword({
      email: `${name}@demo.prost.local`,
      password: "prost-demo-2026",
    });
    setBusy(false);
    if (error) setError(error.message);
    else {
      router.push("/feed");
      router.refresh();
    }
  }

  return (
    <main className="mx-auto flex min-h-dvh max-w-lg flex-col justify-center px-6 pb-16 safe-top">
      <div className="mb-10 text-center">
        <div className="mb-3 text-6xl">🍻</div>
        <h1 className="ios-large-title">Prost</h1>
        <p className="mt-1 text-[16px] text-label-2">
          Biergärten, Freunde & das günstigste Helle in München.
        </p>
      </div>

      <form onSubmit={sendCode} className="space-y-3">
        <Input
          type="email"
          inputMode="email"
          autoComplete="email"
          placeholder="deine@email.de"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          required
        />
        <Button type="submit" disabled={busy || !email}>
          {busy ? <Spinner className="mx-auto border-white/40 border-t-white" /> : "Code senden"}
        </Button>
      </form>

      {error && <p className="mt-3 text-center text-[14px] text-red">{error}</p>}

      <p className="mt-4 text-center text-[13px] text-label-2">
        Wir senden dir einen 6-stelligen Anmelde-Code. Kein Passwort nötig.
      </p>

      {process.env.NEXT_PUBLIC_DEMO === "1" && (
        <div className="mt-10">
          <p className="mb-2 text-center text-[13px] uppercase tracking-wide text-label-3">
            Demo-Konten
          </p>
          <div className="grid grid-cols-4 gap-2">
            {DEMO_USERS.map((n) => (
              <button
                key={n}
                onClick={() => demoLogin(n)}
                disabled={busy}
                className="pressable rounded-xl bg-bg-elevated py-2.5 text-[15px] font-medium"
              >
                {n}
              </button>
            ))}
          </div>
        </div>
      )}
    </main>
  );
}
