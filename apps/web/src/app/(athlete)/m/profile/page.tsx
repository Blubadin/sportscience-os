"use client";

import { useEffect, useState, type FormEvent } from "react";
import Link from "next/link";
import { LogOut, Scale, ShieldCheck } from "lucide-react";
import { apiFetch } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-store";
import { StatusBadge } from "@/components/ui/StatusBadge";

interface AthleteBasic {
  id: string;
  athlete_code: string;
  display_name: string;
  team_name: string | null;
  latest_weight_kg: string | null;
  nutrition_display_mode: string;
}

export default function AthleteProfileMobilePage() {
  const { user, logout } = useAuth();
  const [athlete, setAthlete] = useState<AthleteBasic | null>(null);
  const [weight, setWeight] = useState("");
  const [savedMsg, setSavedMsg] = useState<string | null>(null);

  const loadData = async () => {
    const list = await apiFetch<AthleteBasic[]>("/api/v1/athletes");
    if (list.length > 0) {
      setAthlete(list[0]);
      setWeight(list[0].latest_weight_kg ?? "");
    }
  };

  useEffect(() => {
    void loadData();
  }, []);

  const handleLogWeight = async (e: FormEvent) => {
    e.preventDefault();
    if (!athlete || !weight) return;
    await apiFetch(`/api/v1/athletes/${athlete.id}/anthropometry`, {
      method: "POST",
      body: JSON.stringify({
        measured_at: new Date().toISOString().slice(0, 10),
        weight_kg: Number(weight),
        method: "SCALE",
      }),
    });
    setSavedMsg("บันทึกน้ำหนักเรียบร้อยแล้ว");
    setTimeout(() => setSavedMsg(null), 2500);
    await loadData();
  };

  return (
    <div className="space-y-4">
      <div className="bg-surface border border-border-subtle rounded-2xl p-5 space-y-2">
        <div className="flex items-center justify-between">
          <h1 className="text-base font-semibold text-ink-primary">
            {user?.full_name}
          </h1>
          <StatusBadge label="ATHLETE" tone="teal" />
        </div>
        <p className="text-xs text-ink-muted font-mono">
          {athlete?.athlete_code ?? "-"} · {athlete?.team_name ?? "-"}
        </p>
        <p className="text-xs text-ink-secondary">
          โหมดแสดงผลโภชนาการ: {athlete?.nutrition_display_mode ?? "-"}
        </p>
      </div>

      {/* Quick Weight Log */}
      <form
        onSubmit={(e) => void handleLogWeight(e)}
        className="bg-surface border border-border-subtle rounded-2xl p-4 space-y-3"
      >
        <div className="flex items-center gap-2 text-sm font-semibold text-ink-primary">
          <Scale className="w-4 h-4 text-teal-primary" />
          บันทึกน้ำหนักตัวล่าสุด (kg)
        </div>
        {savedMsg && (
          <p className="text-xs text-teal-primary font-medium">{savedMsg}</p>
        )}
        <div className="flex gap-2">
          <input
            type="number"
            step="0.1"
            required
            value={weight}
            onChange={(e) => setWeight(e.target.value)}
            className="flex-1 rounded-xl border border-border-subtle px-3 py-2 text-sm tabular-nums"
          />
          <button
            type="submit"
            className="px-4 py-2 rounded-xl bg-teal-primary text-white text-xs font-medium"
          >
            บันทึก
          </button>
        </div>
      </form>

      <Link
        href="/consent"
        className="bg-surface border border-border-subtle rounded-2xl p-4 flex items-center justify-between text-sm font-medium text-ink-primary hover:border-teal-primary/40"
      >
        <span className="flex items-center gap-2.5">
          <ShieldCheck className="w-4 h-4 text-teal-primary" />
          ตั้งค่าความยินยอม PDPA มาตรา 26
        </span>
      </Link>

      <button
        type="button"
        onClick={logout}
        className="w-full rounded-2xl border border-border-subtle bg-surface py-3 text-sm font-medium text-red-alert flex items-center justify-center gap-2"
      >
        <LogOut className="w-4 h-4" />
        ออกจากระบบ
      </button>
    </div>
  );
}
