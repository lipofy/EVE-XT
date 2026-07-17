"use client";

import { Suspense, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { supabaseBrowser } from "@/lib/supabase/client";
import { Button } from "@/components/ios/Button";
import { Input } from "@/components/ios/Input";
import { NavHeader } from "@/components/ios/NavHeader";

function VerifyForm() {
  const router = useRouter();
  const email = useSearchParams().get("email") ?? "";
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function verify(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    const { error } = await supabaseBrowser().auth.verifyOtp({
      type: "email",
      email,
      token: code,
    });
    setBusy(false);
    if (error) setError("Code ungültig oder abgelaufen.");
    else {
      router.push("/feed");
      router.refresh();
    }
  }

  return (
    <main className="mx-auto min-h-dvh max-w-lg">
      <NavHeader back="/login" title="Code eingeben" />
      <div className="px-6 pt-10">
        <p className="mb-6 text-center text-[15px] text-label-2">
          Wir haben einen 6-stelligen Code an{" "}
          <span className="font-medium text-label">{email}</span> geschickt.
        </p>
        <form onSubmit={verify} className="space-y-3">
          <Input
            inputMode="numeric"
            autoComplete="one-time-code"
            pattern="[0-9]{6}"
            maxLength={6}
            placeholder="123456"
            className="text-center text-[28px] tracking-[0.5em]"
            value={code}
            onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))}
            required
          />
          <Button type="submit" disabled={busy || code.length !== 6}>
            Anmelden
          </Button>
        </form>
        {error && <p className="mt-3 text-center text-[14px] text-red">{error}</p>}
      </div>
    </main>
  );
}

export default function VerifyPage() {
  return (
    <Suspense>
      <VerifyForm />
    </Suspense>
  );
}
