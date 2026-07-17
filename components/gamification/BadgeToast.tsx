"use client";

import { useEffect, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { supabaseBrowser } from "@/lib/supabase/client";

type Toast = { badge_id: string; name_de: string; icon: string; xp: number };

/** Listens for freshly awarded badges via Realtime and shows an iOS-style banner. */
export function BadgeToastListener({ userId }: { userId: string }) {
  const [toast, setToast] = useState<Toast | null>(null);

  useEffect(() => {
    const supabase = supabaseBrowser();
    const channel = supabase
      .channel("badge-toasts")
      .on(
        "postgres_changes",
        {
          event: "INSERT",
          schema: "public",
          table: "user_badges",
          filter: `user_id=eq.${userId}`,
        },
        async (payload) => {
          const badgeId = (payload.new as { badge_id: string }).badge_id;
          const { data } = await supabase
            .from("badges")
            .select("id,name_de,icon,xp_reward")
            .eq("id", badgeId)
            .single();
          if (data) {
            setToast({
              badge_id: data.id,
              name_de: data.name_de,
              icon: data.icon,
              xp: data.xp_reward,
            });
            setTimeout(() => setToast(null), 4200);
          }
        }
      )
      .subscribe();
    return () => {
      supabase.removeChannel(channel);
    };
  }, [userId]);

  return (
    <AnimatePresence>
      {toast && (
        <motion.div
          initial={{ y: -80, opacity: 0 }}
          animate={{ y: 0, opacity: 1 }}
          exit={{ y: -80, opacity: 0 }}
          transition={{ type: "spring", damping: 24, stiffness: 320 }}
          className="ios-material fixed inset-x-4 top-[max(env(safe-area-inset-top),12px)] z-[60] mx-auto flex max-w-md items-center gap-3 rounded-2xl border border-separator/50 p-3 shadow-xl"
        >
          <span className="text-3xl">{toast.icon}</span>
          <div className="min-w-0">
            <p className="text-[15px] font-semibold">
              Neues Abzeichen: {toast.name_de}
            </p>
            <p className="text-[13px] text-label-2">+{toast.xp} XP</p>
          </div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
