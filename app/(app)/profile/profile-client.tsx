"use client";

import { useRouter } from "next/navigation";
import { supabaseBrowser } from "@/lib/supabase/client";
import { Avatar, type AvatarConfig } from "@/components/social/Avatar";
import { ListItem } from "@/components/ios/ListGroup";
import { LogOut } from "lucide-react";

export function ProfileHeader({
  profile,
}: {
  profile: {
    handle: string | null;
    display_name: string | null;
    avatar_config: unknown;
    level: number | null;
    home_stadtteil: string | null;
  };
}) {
  return (
    <div className="flex items-center gap-4">
      <Avatar
        config={profile.avatar_config as AvatarConfig}
        seed={profile.handle ?? "?"}
        size={72}
      />
      <div>
        <h2 className="text-[22px] font-bold leading-tight">
          {profile.display_name || profile.handle}
        </h2>
        <p className="text-[15px] text-label-2">@{profile.handle}</p>
      </div>
    </div>
  );
}

export function SignOutItem() {
  const router = useRouter();
  return (
    <ListItem
      icon={<LogOut size={22} className="text-red" />}
      title="Abmelden"
      destructive
      onClick={async () => {
        await supabaseBrowser().auth.signOut();
        router.push("/login");
        router.refresh();
      }}
    />
  );
}
