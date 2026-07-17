"use client";

import { use, useEffect, useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import imageCompression from "browser-image-compression";
import { supabaseBrowser } from "@/lib/supabase/client";
import { NavHeader } from "@/components/ios/NavHeader";
import { Avatar, type AvatarConfig } from "@/components/social/Avatar";
import { Spinner } from "@/components/ios/misc";
import { ArrowUp, ImagePlus } from "lucide-react";

type Message = {
  id: string;
  sender_id: string;
  body: string | null;
  image_path: string | null;
  created_at: string;
};

export default function ChatPage({
  params,
}: {
  params: Promise<{ conversationId: string }>;
}) {
  const { conversationId } = use(params);
  const supabase = supabaseBrowser();
  const qc = useQueryClient();
  const [text, setText] = useState("");
  const [sending, setSending] = useState(false);
  const [imageUrls, setImageUrls] = useState<Record<string, string>>({});
  const bottomRef = useRef<HTMLDivElement>(null);
  const fileRef = useRef<HTMLInputElement>(null);

  const { data: me } = useQuery({
    queryKey: ["me"],
    queryFn: async () => (await supabase.auth.getUser()).data.user,
  });

  const { data: conv } = useQuery({
    queryKey: ["conv", conversationId],
    queryFn: async () => {
      const { data } = await supabase
        .from("conversations")
        .select(
          "id,is_group,title,conversation_members(user_id,profiles(handle,display_name,avatar_config))"
        )
        .eq("id", conversationId)
        .single();
      return data;
    },
  });

  const { data: messages, isLoading } = useQuery({
    queryKey: ["messages", conversationId],
    queryFn: async () => {
      const { data } = await supabase
        .from("messages")
        .select("id,sender_id,body,image_path,created_at")
        .eq("conversation_id", conversationId)
        .order("created_at", { ascending: true })
        .limit(200);
      return (data ?? []) as Message[];
    },
  });

  // realtime incoming messages
  useEffect(() => {
    const channel = supabase
      .channel(`conv-${conversationId}`)
      .on(
        "postgres_changes",
        {
          event: "INSERT",
          schema: "public",
          table: "messages",
          filter: `conversation_id=eq.${conversationId}`,
        },
        () => qc.invalidateQueries({ queryKey: ["messages", conversationId] })
      )
      .subscribe();
    return () => {
      supabase.removeChannel(channel);
    };
  }, [conversationId, supabase, qc]);

  // mark read + scroll down on new messages
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
    if (me && messages?.length) {
      supabase
        .from("conversation_members")
        .update({ last_read_at: new Date().toISOString() })
        .eq("conversation_id", conversationId)
        .eq("user_id", me.id)
        .then(() => qc.invalidateQueries({ queryKey: ["conversations"] }));
    }
  }, [messages?.length, me, conversationId, supabase, qc]);

  // signed URLs for images (private bucket)
  useEffect(() => {
    const paths = (messages ?? [])
      .filter((m) => m.image_path && !imageUrls[m.image_path])
      .map((m) => m.image_path!) as string[];
    if (!paths.length) return;
    supabase.storage
      .from("chat-images")
      .createSignedUrls(paths, 3600)
      .then(({ data }) => {
        if (!data) return;
        setImageUrls((prev) => {
          const next = { ...prev };
          data.forEach((d, i) => {
            if (d.signedUrl) next[paths[i]] = d.signedUrl;
          });
          return next;
        });
      });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [messages]);

  async function send(image?: File) {
    if (!me || (!text.trim() && !image)) return;
    setSending(true);
    try {
      let image_path: string | null = null;
      if (image) {
        const compressed = await imageCompression(image, {
          maxWidthOrHeight: 1280,
          maxSizeMB: 0.7,
          fileType: "image/webp",
        });
        image_path = `${conversationId}/${me.id}-${Date.now()}.webp`;
        const { error } = await supabase.storage
          .from("chat-images")
          .upload(image_path, compressed, { contentType: "image/webp" });
        if (error) throw error;
      }
      await supabase.from("messages").insert({
        conversation_id: conversationId,
        sender_id: me.id,
        body: text.trim() || null,
        image_path,
      });
      setText("");
      qc.invalidateQueries({ queryKey: ["messages", conversationId] });
    } finally {
      setSending(false);
    }
  }

  const memberOf = (id: string) =>
    conv?.conversation_members.find((m) => m.user_id === id)?.profiles;

  const others = conv?.conversation_members.filter((m) => m.user_id !== me?.id);
  const title = conv?.is_group
    ? conv.title || "Stammtisch"
    : others?.[0]?.profiles?.display_name ||
      others?.[0]?.profiles?.handle ||
      "Chat";

  return (
    <main className="flex h-dvh flex-col pb-0">
      <NavHeader back="/chat" title={title} />

      <div className="no-scrollbar flex-1 space-y-2 overflow-y-auto px-4 py-3 pb-24">
        {isLoading && (
          <div className="flex justify-center py-10">
            <Spinner />
          </div>
        )}
        {messages?.map((m, i) => {
          const mine = m.sender_id === me?.id;
          const sender = memberOf(m.sender_id);
          const showAvatar =
            !mine && (i === 0 || messages[i - 1].sender_id !== m.sender_id);
          return (
            <div
              key={m.id}
              className={`flex items-end gap-2 ${mine ? "justify-end" : ""}`}
            >
              {!mine &&
                (showAvatar ? (
                  <Avatar
                    config={sender?.avatar_config as AvatarConfig}
                    seed={sender?.handle ?? "?"}
                    size={26}
                  />
                ) : (
                  <span className="w-[26px]" />
                ))}
              <div
                className={`max-w-[75%] overflow-hidden rounded-2xl ${
                  mine
                    ? "rounded-br-md bg-tint text-white"
                    : "rounded-bl-md bg-bg-elevated"
                }`}
              >
                {m.image_path && imageUrls[m.image_path] && (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img
                    src={imageUrls[m.image_path]}
                    alt=""
                    className="max-h-64 w-full object-cover"
                  />
                )}
                {m.body && (
                  <p className="px-3 py-2 text-[16px] leading-snug">{m.body}</p>
                )}
              </div>
            </div>
          );
        })}
        <div ref={bottomRef} />
      </div>

      <div className="ios-material fixed inset-x-0 bottom-0 z-40 mx-auto max-w-lg border-t border-separator/60 px-3 pb-[max(env(safe-area-inset-bottom),10px)] pt-2">
        <div className="flex items-end gap-2">
          <button
            onClick={() => fileRef.current?.click()}
            className="pressable p-2 text-tint"
            aria-label="Bild senden"
          >
            <ImagePlus size={24} />
          </button>
          <input
            ref={fileRef}
            type="file"
            accept="image/*"
            hidden
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) send(f);
              e.target.value = "";
            }}
          />
          <input
            className="flex-1 rounded-full bg-fill-2 px-4 py-2.5 text-[16px] outline-none placeholder:text-label-3"
            placeholder="Nachricht…"
            value={text}
            onChange={(e) => setText(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                send();
              }
            }}
          />
          <button
            onClick={() => send()}
            disabled={sending || !text.trim()}
            className="pressable-scale mb-0.5 flex size-9 items-center justify-center rounded-full bg-tint text-white disabled:opacity-40"
            aria-label="Senden"
          >
            <ArrowUp size={20} strokeWidth={2.6} />
          </button>
        </div>
      </div>
    </main>
  );
}
