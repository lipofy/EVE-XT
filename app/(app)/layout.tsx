import { redirect } from "next/navigation";
import { supabaseServer } from "@/lib/supabase/server";
import { TabBar } from "@/components/ios/TabBar";
import { BadgeToastListener } from "@/components/gamification/BadgeToast";

export default async function AppLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const supabase = await supabaseServer();
  const {
    data: { user },
  } = await supabase.auth.getUser();
  if (!user) redirect("/login");

  const { data: profile } = await supabase
    .from("profiles")
    .select("handle")
    .eq("id", user.id)
    .single();
  if (!profile?.handle) redirect("/onboarding");

  return (
    <div className="mx-auto min-h-dvh max-w-lg pb-[calc(var(--tabbar-h)+env(safe-area-inset-bottom))]">
      {children}
      <TabBar />
      <BadgeToastListener userId={user.id} />
    </div>
  );
}
