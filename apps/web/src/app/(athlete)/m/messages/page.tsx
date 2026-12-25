"use client";

import { useEffect, useState, type FormEvent } from "react";
import Link from "next/link";
import { Send, Utensils } from "lucide-react";
import { apiFetch, API_BASE_URL, getStoredTokens } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-store";

interface AthleteBasic {
  id: string;
}

interface ChatMessage {
  id: string;
  sender_id: string;
  sender_name: string | null;
  sender_role: string | null;
  linked_entity_type: string | null;
  linked_entity_id: string | null;
  body: string;
  created_at: string;
}

export default function AthleteMessagesPage() {
  const { user } = useAuth();
  const [athleteId, setAthleteId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [body, setBody] = useState("");
  const [sending, setSending] = useState(false);

  const loadMessages = async (aid: string) => {
    const res = await apiFetch<ChatMessage[]>(`/api/v1/athletes/${aid}/messages`);
    setMessages(res);
  };

  useEffect(() => {
    void (async () => {
      const list = await apiFetch<AthleteBasic[]>("/api/v1/athletes");
      if (list.length === 0) return;
      const aid = list[0].id;
      setAthleteId(aid);
      await loadMessages(aid);
    })();
  }, []);

  useEffect(() => {
    if (!user || !athleteId) return;
    const { accessToken } = getStoredTokens();
    if (!accessToken) return;
    const wsBase = API_BASE_URL
      ? API_BASE_URL.replace(/^http/, "ws")
      : `ws://${window.location.hostname}:8000`;
    const ws = new WebSocket(
      `${wsBase}/api/v1/ws/organizations/${user.organization_id}/events?token=${encodeURIComponent(accessToken)}`
    );
    ws.onmessage = (event) => {
      try {
        const parsed = JSON.parse(event.data);
        if (parsed.type === "message.created" && parsed.payload?.athlete_id === athleteId) {
          void loadMessages(athleteId);
        }
      } catch {
        // ignore malformed frames
      }
    };
    return () => ws.close();
  }, [user, athleteId]);

  const handleSend = async (e: FormEvent) => {
    e.preventDefault();
    if (!athleteId || !body.trim()) return;
    setSending(true);
    try {
      await apiFetch(`/api/v1/athletes/${athleteId}/messages`, {
        method: "POST",
        body: JSON.stringify({ body: body.trim() }),
      });
      setBody("");
      await loadMessages(athleteId);
    } finally {
      setSending(false);
    }
  };

  return (
    <div className="flex flex-col h-[calc(100vh-8rem)]">
      <div className="pb-3 border-b border-border-subtle">
        <h1 className="text-lg font-semibold text-ink-primary">
          แชทกับนักโภชนาการ (Messages)
        </h1>
        <p className="text-xs text-ink-muted">Real-time WebSocket</p>
      </div>

      <div className="flex-1 overflow-y-auto py-4 space-y-3">
        {messages.length === 0 ? (
          <p className="text-center text-xs text-ink-muted py-8">
            ยังไม่มีข้อความ เริ่มสนทนากับทีมดูแลได้เลยครับ
          </p>
        ) : (
          messages.map((m) => {
            const isMine = m.sender_id === user?.id;
            return (
              <div
                key={m.id}
                className={`flex ${isMine ? "justify-end" : "justify-start"}`}
              >
                <div
                  className={`max-w-[82%] rounded-2xl px-3.5 py-2.5 text-xs space-y-1.5 ${
                    isMine
                      ? "bg-navy-primary text-white"
                      : "bg-surface border border-border-subtle text-ink-primary"
                  }`}
                >
                  {!isMine && (
                    <p className="text-[10px] font-semibold text-teal-primary">
                      {m.sender_name ?? m.sender_role}
                    </p>
                  )}
                  {m.linked_entity_type === "FOOD_LOG" && (
                    <Link
                      href="/m/diary"
                      className={`flex items-center gap-1.5 px-2 py-1 rounded-lg text-[10px] font-medium ${
                        isMine
                          ? "bg-navy-hover text-slate-200"
                          : "bg-teal-soft text-teal-primary"
                      }`}
                    >
                      <Utensils className="w-3 h-3" />
                      อ้างอิงมื้ออาหาร (ดูใน Diary)
                    </Link>
                  )}
                  <p className="leading-relaxed whitespace-pre-wrap">{m.body}</p>
                </div>
              </div>
            );
          })
        )}
      </div>

      <form onSubmit={(e) => void handleSend(e)} className="pt-2 flex gap-2">
        <input
          value={body}
          onChange={(e) => setBody(e.target.value)}
          placeholder="พิมพ์ข้อความ..."
          className="flex-1 rounded-xl border border-border-subtle bg-surface px-3.5 py-2 text-sm"
        />
        <button
          type="submit"
          disabled={sending || !body.trim()}
          className="px-4 rounded-xl bg-teal-primary text-white disabled:opacity-50"
          aria-label="Send"
        >
          <Send className="w-4 h-4" />
        </button>
      </form>
    </div>
  );
}
