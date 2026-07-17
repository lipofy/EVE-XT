"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { supabaseBrowser } from "@/lib/supabase/client";
import { Button } from "@/components/ios/Button";

export function ProfileActions({
  profileId,
  handle,
  friendshipStatus,
}: {
  profileId: string;
  handle: string;
  friendshipStatus: string | null;
}) {
  const supabase = supabaseBrowser();
  const router = useRouter();
  const [status, setStatus] = useState(friendshipStatus);
  const [busy, setBusy] = useState(false);

  async function addFriend() {
    setBusy(true);
    const { error } = await supabase.rpc("request_friend", { p_handle: handle });
    if (!error) setStatus("pending");
    setBusy(false);
  }

  async function openChat() {
    setBusy(true);
    const { data } = await supabase.rpc("ensure_dm", { p_other: profileId });
    setBusy(false);
    if (data) router.push(`/chat/${data}`);
  }

  if (status === "accepted") {
    return (
      <Button variant="tinted" onClick={openChat} disabled={busy}>
        💬 Nachricht schreiben
      </Button>
    );
  }
  if (status === "pending") {
    return (
      <Button variant="plain" disabled>
        Anfrage ausstehend…
      </Button>
    );
  }
  return (
    <Button onClick={addFriend} disabled={busy}>
      🍻 Freundschaft anfragen
    </Button>
  );
}
