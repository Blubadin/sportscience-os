"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { CheckCircle2, Droplets, Flame, MessageSquare } from "lucide-react";
import { apiFetch } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-store";
import { isUnsent, mealSlotLabel, workflowStatusLabel } from "@/lib/food-log";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { AthleteFlameCard } from "@/components/gamification/AthleteFlameCard";

interface AthleteBasic {
  id: string;
  athlete_code: string;
  display_name: string;
  nutrition_display_mode: "FULL_MACROS" | "PORTION_BLOCKS" | "ADHERENCE_ONLY";
  gamification_enabled: boolean;
  current_streak_days: number | null;
}

interface FoodLogItem {
  id: string;
  meal_slot: string;
  workflow_status: string;
  is_clinically_verified: boolean;
  total_kcal: string | null;
}

interface HydrationItem {
  id: string;
  fluid_ml: number;
  urine_color_score: number | null;
}

const URINE_COLORS = [
  "#FAF8E4",
  "#F5F0B5",
  "#EFE383",
  "#EBD452",
  "#DFBC2E",
  "#CBA01E",
  "#A97F13",
  "#7D590A",
];

export default function AthleteHomePage() {
  const { user } = useAuth();
  const [athlete, setAthlete] = useState<AthleteBasic | null>(null);
  const [logs, setLogs] = useState<FoodLogItem[]>([]);
  const [fluidToday, setFluidToday] = useState(0);
  const [urine, setUrine] = useState<number | null>(null);
  const [toast, setToast] = useState<string | null>(null);
  const [flameRefresh, setFlameRefresh] = useState(0);
  const [sleepHours, setSleepHours] = useState("7.5");
  const [soreness, setSoreness] = useState("2");
  const [giFlag, setGiFlag] = useState(false);

  const saveRecovery = async () => {
    if (!athlete) return;
    await apiFetch(`/api/v1/athletes/${athlete.id}/recovery-logs`, {
      method: "POST",
      body: JSON.stringify({
        sleep_hours: Number(sleepHours),
        muscle_soreness: Number(soreness),
        gi_distress_flag: giFlag,
      }),
    });
    setToast("บันทึกการฟื้นฟูเรียบร้อย (+5 แต้ม)");
    setTimeout(() => setToast(null), 2500);
    await loadData();
  };

  const loadData = async () => {
    const list = await apiFetch<AthleteBasic[]>("/api/v1/athletes");
    if (list.length === 0) return;
    const ath = list[0];
    setAthlete(ath);
    const today = new Date().toISOString().slice(0, 10);
    const [foodRes, hydRes] = await Promise.all([
      apiFetch<FoodLogItem[]>(`/api/v1/athletes/${ath.id}/food-logs?log_date=${today}`),
      apiFetch<HydrationItem[]>(`/api/v1/athletes/${ath.id}/hydration-logs?log_date=${today}`),
    ]);
    setLogs(foodRes);
    setFluidToday(hydRes.reduce((sum, h) => sum + h.fluid_ml, 0));
    setFlameRefresh((k) => k + 1);
  };

  useEffect(() => {
    void loadData();
    const handler = () => {
      setToast("+15 แต้ม เติมไฟสำเร็จ!");
      setTimeout(() => setToast(null), 3000);
      void loadData();
    };
    window.addEventListener("ss:food-logged", handler);
    return () => window.removeEventListener("ss:food-logged", handler);
  }, []);

  const quickAddWater = async (ml: number, urineScore?: number) => {
    if (!athlete) return;
    await apiFetch(`/api/v1/athletes/${athlete.id}/hydration-logs`, {
      method: "POST",
      body: JSON.stringify({
        fluid_ml: ml,
        urine_color_score: urineScore ?? null,
      }),
    });
    if (urineScore) setUrine(urineScore);
    setToast(
      ml > 0
        ? `บันทึกน้ำดื่ม +${ml} ml เรียบร้อย (+5 แต้ม)`
        : "บันทึกสีปัสสาวะเรียบร้อย (+5 แต้ม)"
    );
    setTimeout(() => setToast(null), 2500);
    await loadData();
  };

  const handleAcknowledge = async (logId: string) => {
    await apiFetch(`/api/v1/food-logs/${logId}/acknowledge`, { method: "POST" });
    setToast("รับทราบคำแนะนำแล้ว (+5 แต้ม)");
    setTimeout(() => setToast(null), 2500);
    await loadData();
  };

  const pendingFeedback = logs.find((l) => l.workflow_status === "FEEDBACK_SENT");

  return (
    <div className="space-y-4">
      {/* Greeting */}
      <div className="flex items-center justify-between">
        <div>
          <p className="text-xs text-ink-muted">วันนี้ · Asia/Bangkok</p>
          <h1 className="text-lg font-semibold text-ink-primary">
            สวัสดี, {user?.full_name.split(" ")[0]}
          </h1>
        </div>
        {athlete?.gamification_enabled && athlete.current_streak_days !== null && (
          <div className="inline-flex items-center gap-1 px-3 py-1 rounded-full bg-teal-soft text-teal-primary text-xs font-semibold tabular-nums">
            <Flame className="w-3.5 h-3.5" />
            {athlete.current_streak_days} วันติด
          </div>
        )}
      </div>

      {toast && (
        <div className="rounded-lg bg-teal-primary text-white px-3.5 py-2 text-xs font-medium flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4" />
          {toast}
        </div>
      )}

      {/* Fueling Flame Hero Widget (auto-hides if gamification_enabled=false) */}
      {athlete && (
        <AthleteFlameCard athleteId={athlete.id} refreshKey={flameRefresh} />
      )}

      {/* Day Type Card */}
      <section className="bg-navy-primary text-white rounded-2xl p-4 space-y-2">
        <div className="flex items-center justify-between">
          <span className="text-[11px] uppercase tracking-wider text-slate-300">
            Today&apos;s Day Type
          </span>
          <StatusBadge label="MODERATE" tone="teal" />
        </div>
        <p className="text-base font-semibold">วันซ้อมปานกลาง (1 ชั่วโมง)</p>
        <p className="text-xs text-slate-300">
          เน้นคาร์โบไฮเดรตเพียงพอก่อนซ้อม และโปรตีนฟื้นฟูหลังซ้อม 0–2 ชม.
        </p>
      </section>

      {/* Latest Dietitian Feedback Card */}
      {pendingFeedback && (
        <section className="bg-amber-soft border border-amber-warning/35 rounded-2xl p-4 space-y-3">
          <div className="flex items-center gap-2 text-xs font-semibold text-ink-primary">
            <MessageSquare className="w-4 h-4 text-amber-warning" />
            <span>คำแนะนำใหม่จากนักโภชนาการ ({pendingFeedback.meal_slot})</span>
          </div>
          <button
            type="button"
            onClick={() => void handleAcknowledge(pendingFeedback.id)}
            className="w-full py-2 rounded-xl bg-teal-primary text-white text-xs font-semibold"
          >
            รับทราบคำแนะนำ
          </button>
        </section>
      )}

      {/* Quick Hydration + Urine Color Chart (1-8) */}
      <section className="bg-surface border border-border-subtle rounded-2xl p-4 space-y-3">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2 text-sm font-semibold text-ink-primary">
            <Droplets className="w-4 h-4 text-teal-primary" />
            น้ำดื่มวันนี้
          </div>
          <span className="text-sm font-semibold text-teal-primary tabular-nums">
            {fluidToday} ml
          </span>
        </div>
        <div className="grid grid-cols-2 gap-2">
          <button
            type="button"
            onClick={() => void quickAddWater(250)}
            className="py-2 rounded-xl bg-canvas border border-border-subtle text-xs font-medium text-ink-primary hover:border-teal-primary"
          >
            +250 ml (1 แก้ว)
          </button>
          <button
            type="button"
            onClick={() => void quickAddWater(500)}
            className="py-2 rounded-xl bg-canvas border border-border-subtle text-xs font-medium text-ink-primary hover:border-teal-primary"
          >
            +500 ml (1 ขวด)
          </button>
        </div>
        <div className="space-y-1.5">
          <p className="text-[11px] text-ink-muted">
            Urine Color Chart (แตะระดับสีปัสสาวะ 1–8)
          </p>
          <div className="grid grid-cols-8 gap-1">
            {URINE_COLORS.map((hex, idx) => {
              const score = idx + 1;
              return (
                <button
                  key={score}
                  type="button"
                  onClick={() => void quickAddWater(0, score)}
                  style={{ backgroundColor: hex }}
                  className={`h-7 rounded-md text-[10px] font-semibold border ${
                    idx >= 6 ? "text-white" : "text-slate-800"
                  } ${
                    urine === score ? "ring-2 ring-navy-primary" : "border-slate-300/60"
                  }`}
                >
                  {score}
                </button>
              );
            })}
          </div>
        </div>
      </section>

      {/* 30-Second Daily Recovery Check-in */}
      <section className="bg-surface border border-border-subtle rounded-2xl p-4 space-y-3">
        <h2 className="text-sm font-semibold text-ink-primary">
          เช็กอินการฟื้นฟู (30 วินาที)
        </h2>
        <div className="grid grid-cols-2 gap-2 text-xs">
          <label className="space-y-1">
            <span className="text-ink-muted">ชั่วโมงการนอน</span>
            <input
              type="number"
              step="0.5"
              min="0"
              max="16"
              value={sleepHours}
              onChange={(e) => setSleepHours(e.target.value)}
              className="w-full rounded-lg border border-border-subtle px-2.5 py-1.5 tabular-nums"
            />
          </label>
          <label className="space-y-1">
            <span className="text-ink-muted">เมื่อยล้า (1–5)</span>
            <input
              type="number"
              min="1"
              max="5"
              value={soreness}
              onChange={(e) => setSoreness(e.target.value)}
              className="w-full rounded-lg border border-border-subtle px-2.5 py-1.5 tabular-nums"
            />
          </label>
        </div>
        <label className="flex items-center gap-2 text-xs text-ink-secondary">
          <input
            type="checkbox"
            checked={giFlag}
            onChange={(e) => setGiFlag(e.target.checked)}
            className="accent-amber-warning"
          />
          มีอาการท้องอืด/ปวดท้องขณะซ้อม (GI Distress)
        </label>
        <button
          type="button"
          onClick={() => void saveRecovery()}
          className="w-full py-2 rounded-xl bg-navy-primary text-white text-xs font-medium"
        >
          บันทึกเช็กอินการฟื้นฟู (+5 แต้ม)
        </button>
      </section>

      {/* Today's Meals Summary */}
      <section className="bg-surface border border-border-subtle rounded-2xl p-4 space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold text-ink-primary">
            บันทึกมื้ออาหารวันนี้
          </h2>
          <span className="text-xs text-ink-muted tabular-nums">
            {logs.length} มื้อ
          </span>
        </div>
        {logs.length === 0 ? (
          <p className="text-xs text-ink-secondary py-2">
            ยังไม่มีมื้ออาหารที่บันทึกวันนี้ แตะปุ่ม{" "}
            <strong>บันทึกอาหาร</strong> มุมขวาล่างเพื่อเริ่มต้น
          </p>
        ) : (
          <div className="space-y-2">
            {logs.some(isUnsent) && (
              <Link href="/m/diary" className="block text-xs text-teal-primary underline">
                มีมื้อที่ยังไม่ส่ง ไปทำต่อที่ Diary
              </Link>
            )}
            {logs.map((log) => (
              <div
                key={log.id}
                className="flex items-center justify-between bg-canvas rounded-xl px-3 py-2.5 text-xs"
              >
                <div>
                  <p className="font-medium text-ink-primary">{mealSlotLabel(log.meal_slot)}</p>
                  {athlete?.nutrition_display_mode === "FULL_MACROS" &&
                    log.total_kcal !== null && (
                      <p className="text-[11px] text-ink-muted tabular-nums">
                        {Math.round(Number(log.total_kcal))} kcal
                      </p>
                    )}
                </div>
                <StatusBadge
                  label={workflowStatusLabel(log)}
                  tone={log.is_clinically_verified ? "teal" : "amber"}
                />
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
