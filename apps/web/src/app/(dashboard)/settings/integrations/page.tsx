"use client";

import { useEffect, useState } from "react";
import { KeyRound, Plus, Trash2, Webhook } from "lucide-react";
import { apiFetch, ApiError } from "@/lib/api-client";
import { StatusBadge } from "@/components/ui/StatusBadge";

interface ApiKeyItem {
  id: string;
  name: string;
  source_system: string;
  key_prefix: string;
  is_active: boolean;
  last_used_at: string | null;
  created_at: string;
}

export default function IntegrationsSettingsPage() {
  const [keys, setKeys] = useState<ApiKeyItem[]>([]);
  const [newName, setNewName] = useState("Sports Scout v2 Webhook");
  const [createdKey, setCreatedKey] = useState<string | null>(null);
  const [testResult, setTestResult] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadKeys = async () => {
    try {
      const res = await apiFetch<ApiKeyItem[]>("/api/v1/integrations/api-keys");
      setKeys(res);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "โหลด API Keys ไม่สำเร็จ");
    }
  };

  useEffect(() => {
    void loadKeys();
  }, []);

  const handleCreate = async () => {
    setError(null);
    setCreatedKey(null);
    try {
      const res = await apiFetch<ApiKeyItem & { plaintext_key: string }>(
        "/api/v1/integrations/api-keys",
        {
          method: "POST",
          body: JSON.stringify({ name: newName, source_system: "SPORTS_SCOUT_V2" }),
        }
      );
      setCreatedKey(res.plaintext_key);
      await loadKeys();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "สร้าง API Key ไม่สำเร็จ");
    }
  };

  const handleRevoke = async (id: string) => {
    await fetch(`/api/v1/integrations/api-keys/${id}`, {
      method: "DELETE",
      headers: {
        Authorization: `Bearer ${window.localStorage.getItem("ss_access_token") ?? ""}`,
      },
    });
    await loadKeys();
  };

  const handleTestWebhook = async () => {
    if (!createdKey) return;
    setTestResult(null);
    const res = await fetch("/api/v1/integrations/sports-scout/sessions", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-API-Key": createdKey,
      },
      body: JSON.stringify({
        external_session_id: `scout_demo_${Date.now()}`,
        athlete_code: "ATH-2026-001",
        sport: "BADMINTON",
        session_type: "MATCH",
        started_at: new Date().toISOString(),
        duration_min: 68,
        intensity_summary: {
          total_rallies: 94,
          active_play_min: 29.5,
          high_intensity_bouts: 38,
          estimated_eee_kcal: 640,
        },
        video_analysis_url: "https://scout.internal/matches/demo",
        key_tags: ["HIGH_LATERAL_LOAD", "3_SET_MATCH"],
      }),
    });
    const body = await res.json();
    setTestResult(JSON.stringify(body, null, 2));
  };

  return (
    <div className="space-y-6">
      <div className="flex items-center gap-3">
        <Webhook className="w-5 h-5 text-teal-primary" />
        <div>
          <h1 className="text-xl font-semibold text-ink-primary">
            Integrations & Sports Scout v2 Webhook
          </h1>
          <p className="text-sm text-ink-secondary">
            จัดการ API Key แบบ SHA-256 สำหรับเชื่อมต่อ Sports Scout v2 (POST /api/v1/integrations/sports-scout/sessions)
          </p>
        </div>
      </div>

      {error && (
        <div className="rounded-lg bg-red-soft border border-red-alert/25 px-4 py-2.5 text-xs text-red-alert">
          {error}
        </div>
      )}

      {/* Create API key */}
      <div className="bg-surface border border-border-subtle rounded-xl p-5 space-y-4">
        <div className="flex gap-2 flex-wrap">
          <input
            value={newName}
            onChange={(e) => setNewName(e.target.value)}
            className="flex-1 min-w-[220px] rounded-lg border border-border-subtle px-3 py-2 text-sm"
          />
          <button
            type="button"
            onClick={() => void handleCreate()}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-teal-primary text-white text-sm font-medium"
          >
            <Plus className="w-4 h-4" />
            สร้าง API Key
          </button>
        </div>

        {createdKey && (
          <div className="rounded-xl bg-amber-soft border border-amber-warning/35 p-4 space-y-2 text-xs">
            <p className="font-semibold text-ink-primary">
              คัดลอก API Key นี้ไว้ (แสดงเพียงครั้งเดียว):
            </p>
            <code className="block bg-surface px-3 py-2 rounded-lg border border-border-subtle font-mono break-all">
              {createdKey}
            </code>
            <button
              type="button"
              onClick={() => void handleTestWebhook()}
              className="px-3.5 py-1.5 rounded-lg bg-navy-primary text-white font-medium"
            >
              Test Sports Scout v2 Webhook (640 kcal)
            </button>
          </div>
        )}

        {testResult && (
          <pre className="rounded-xl bg-canvas border border-border-subtle p-4 text-[11px] overflow-x-auto">
            {testResult}
          </pre>
        )}
      </div>

      {/* Keys list */}
      <div className="bg-surface border border-border-subtle rounded-xl overflow-hidden">
        <div className="px-5 py-3 bg-canvas border-b border-border-subtle text-xs font-semibold text-ink-primary flex items-center gap-2">
          <KeyRound className="w-4 h-4 text-teal-primary" />
          API Keys ทั้งหมดในองค์กร
        </div>
        <div className="divide-y divide-border-subtle">
          {keys.length === 0 ? (
            <p className="p-5 text-xs text-ink-muted">ยังไม่มี API Key</p>
          ) : (
            keys.map((k) => (
              <div
                key={k.id}
                className="px-5 py-3 flex items-center justify-between gap-3 text-xs"
              >
                <div>
                  <p className="font-medium text-ink-primary">{k.name}</p>
                  <p className="text-ink-muted font-mono">
                    {k.key_prefix}•••••••• · {k.source_system}
                  </p>
                </div>
                <div className="flex items-center gap-3">
                  <StatusBadge
                    label={k.is_active ? "Active" : "Revoked"}
                    tone={k.is_active ? "teal" : "muted"}
                  />
                  {k.is_active && (
                    <button
                      type="button"
                      onClick={() => void handleRevoke(k.id)}
                      className="text-red-alert hover:bg-red-soft p-1.5 rounded-lg"
                      title="Revoke API Key"
                    >
                      <Trash2 className="w-4 h-4" />
                    </button>
                  )}
                </div>
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
