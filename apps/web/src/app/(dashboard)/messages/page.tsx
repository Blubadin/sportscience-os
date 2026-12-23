"use client";

import { useEffect, useState, type FormEvent } from "react";
import Link from "next/link";
import { Send, Utensils } from "lucide-react";
import { apiFetch, API_BASE_URL, getStoredTokens } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-store";

interface AthleteBasic {
  id: string;
  athlete_code: string;
  display_name: string;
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

export default function DesktopMessagesPage() {
  const { user } = useAuth();
  const [athletes, setAthletes] = useState<AthleteBasic[]>([]);
  const [activeAthleteId, setActiveAthleteId] = useState<string | null>(null);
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
      setAthletes(list);
      if (list.length > 0) {
        setActiveAthleteId(list[0].id);
        await loadMessages(list[0].id);
      }
    })();
  }, []);

  useEffect(() => {
    if (!user || !activeAthleteId) return;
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
        if (
          parsed.type === "message.created" &&
          parsed.payload?.athlete_id === activeAthleteId
        ) {
          void loadMessages(activeAthleteId);
        }
      } catch {
        // ignore
      }
    };
    return () => ws.close();
  }, [user, activeAthleteId]);

  const handleSend = async (e: FormEvent) => {
    e.preventDefault();
    if (!activeAthleteId || !body.trim()) return;
    setSending(true);
    try {
      await apiFetch(`/api/v1/athletes/${activeAthleteId}/messages`, {
        method: "POST",
        body: JSON.stringify({ body: body.trim() }),
      });
      setBody("");
      await loadMessages(activeAthleteId);
    } finally {
      setSending(false);
    }
  };

  const activeAthlete = athletes.find((a) => a.id === activeAthleteId);

  return (
    <div className="grid grid-cols-1 md:grid-cols-12 gap-4 h-[calc(100vh-8.5rem)]">
      {/* Athlete Thread List */}
      <aside className="md:col-span-4 bg-surface border border-border-subtle rounded-xl overflow-hidden flex flex-col">
        <div className="px-4 py-3 bg-canvas border-b border-border-subtle text-xs font-semibold text-ink-primary">
          ข้อความนักกีฬา (Messages Inbox)
        </div>
        <div className="flex-1 overflow-y-auto divide-y divide-border-subtle">
          {athletes.map((ath) => (
            <button
              key={ath.id}
              type="button"
              onClick={() => {
                setActiveAthleteId(ath.id);
                void loadMessages(ath.id);
              }}
              className={`w-full text-left px-4 py-3 transition-colors ${
                ath.id === activeAthleteId
                  ? "bg-teal-soft/70 border-l-4 border-teal-primary"
                  : "hover:bg-canvas/60"
              }`}
            >
              <p className="text-xs font-semibold text-ink-primary truncate">
                {ath.display_name}
              </p>
              <p className="text-[11px] font-mono text-ink-muted">
                {ath.athlete_code}
              </p>
            </button>
          ))}
        </div>
      </aside>

      {/* Active Chat Thread */}
      <section className="md:col-span-8 bg-surface border border-border-subtle rounded-xl flex flex-col overflow-hidden">
        <div className="px-5 py-3 border-b border-border-subtle flex items-center justify-between">
          <div>
            <p className="text-sm font-semibold text-ink-primary">
              {activeAthlete?.display_name ?? "เลือกนักกีฬา"}
            </p>
            <p className="text-[11px] text-ink-muted">Real-time WebSocket</p>
          </div>
          {activeAthlete && (
            <Link
              href={`/athletes/${activeAthlete.id}`}
              className="text-xs font-medium text-teal-primary hover:underline"
            >
              เปิดโปรไฟล์
            </Link>
          )}
        </div>

        <div className="flex-1 overflow-y-auto p-5 space-y-3 bg-canvas/40">
          {messages.map((m) => {
            const isMine = m.sender_id === user?.id;
            return (
              <div
                key={m.id}
                className={`flex ${isMine ? "justify-end" : "justify-start"}`}
              >
                <div
                  className={`max-w-[75%] rounded-2xl px-4 py-2.5 text-xs space-y-1.5 ${
                    isMine
                      ? "bg-navy-primary text-white"
                      : "bg-surface border border-border-subtle text-ink-primary"
                  }`}
                >
                  {m.linked_entity_type === "FOOD_LOG" && (
                    <span
                      className={`inline-flex items-center gap-1 px-2 py-0.5 rounded text-[10px] font-medium ${
                        isMine
                          ? "bg-navy-hover text-slate-200"
                          : "bg-teal-soft text-teal-primary"
                      }`}
                    >
                      <Utensils className="w-3 h-3" />
                      อ้างอิงมื้ออาหาร (FOOD_LOG)
                    </span>
                  )}
                  <p className="whitespace-pre-wrap leading-relaxed">{m.body}</p>
                </div>
              </div>
            );
          })}
        </div>

        <form
          onSubmit={(e) => void handleSend(e)}
          className="p-3 border-t border-border-subtle flex gap-2 bg-surface"
        >
          <input
            value={body}
            onChange={(e) => setBody(e.target.value)}
            placeholder="พิมพ์ข้อความถึงนักกีฬา..."
            className="flex-1 rounded-lg border border-border-subtle px-3 py-2 text-sm"
          />
          <button
            type="submit"
            disabled={sending || !body.trim()}
            className="px-4 rounded-lg bg-teal-primary text-white disabled:opacity-50"
            aria-label="Send message"
          >
            <Send className="w-4 h-4" />
          </button>
        </form>
      </section>
    </div>
  );
}
