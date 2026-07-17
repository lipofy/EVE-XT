"use client";

import { AnimatePresence, motion } from "framer-motion";
import { useEffect } from "react";

/** iOS-style bottom sheet with grabber, spring animation and backdrop. */
export function Sheet({
  open,
  onClose,
  children,
  title,
  full,
}: {
  open: boolean;
  onClose: () => void;
  children: React.ReactNode;
  title?: React.ReactNode;
  full?: boolean;
}) {
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  return (
    <AnimatePresence>
      {open && (
        <>
          <motion.div
            className="fixed inset-0 z-50 bg-black/40"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            onClick={onClose}
          />
          <motion.div
            className={`fixed inset-x-0 bottom-0 z-50 mx-auto max-w-lg rounded-t-[20px] bg-bg-elevated ${
              full ? "top-12" : "max-h-[88dvh]"
            } flex flex-col`}
            initial={{ y: "100%" }}
            animate={{ y: 0 }}
            exit={{ y: "100%" }}
            transition={{ type: "spring", damping: 32, stiffness: 380 }}
            drag="y"
            dragConstraints={{ top: 0 }}
            dragElastic={{ top: 0, bottom: 0.6 }}
            onDragEnd={(_, info) => {
              if (info.offset.y > 120 || info.velocity.y > 600) onClose();
            }}
          >
            <div className="flex justify-center pb-1 pt-2">
              <div className="h-[5px] w-9 rounded-full bg-fill" />
            </div>
            {title && (
              <div className="px-4 pb-2 text-center text-[17px] font-semibold">
                {title}
              </div>
            )}
            <div className="no-scrollbar flex-1 overflow-y-auto overscroll-contain pb-[max(env(safe-area-inset-bottom),16px)]">
              {children}
            </div>
          </motion.div>
        </>
      )}
    </AnimatePresence>
  );
}
