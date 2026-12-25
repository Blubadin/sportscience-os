"use client";

import { useEffect, useState } from "react";
import { CheckCircle2 } from "lucide-react";
import { apiFetch } from "@/lib/api-client";
import {
  isUnsent,
  mealSlotLabel,
  workflowStatusLabel,
  type AIPhotoStatus,
  type DisplayMode,
  type FoodLog,
} from "@/lib/food-log";
import { MealReviewSheet } from "@/components/athlete/MealReviewSheet";
import { StatusBadge } from "@/components/ui/StatusBadge";

interface AthleteBasic {
  id: string;
  nutrition_display_mode: DisplayMode;
}

export default function AthleteDiaryPage() {
  const [athlete, setAthlete] = useState<AthleteBasic | null>(null);
  const [logs, setLogs] = useState<FoodLog[]>([]);
  const [resuming, setResuming] = useState<FoodLog | null>(null);
  const [aiStatus, setAiStatus] = useState<AIPhotoStatus>("OFF");

  const loadData = async () => {
    const list = await apiFetch<AthleteBasic[]>("/api/v1/athletes");
    if (list.length === 0) return;
    setAthlete(list[0]);
    const res = await apiFetch<FoodLog[]>(`/api/v1/athletes/${list[0].id}/food-logs`);
    setLogs(res);
    if (res.some(isUnsent)) {
      const ai = await apiFetch<{ status: AIPhotoStatus }>(
        `/api/v1/ai/athletes/${list[0].id}/photo-status`
      ).catch(() => ({ status: "OFF" as const }));
      setAiStatus(ai.status);
    }
  };

  useEffect(() => {
    void loadData();
    const handler = () => void loadData();
    window.addEventListener("ss:food-logged", handler);
    return () => window.removeEventListener("ss:food-logged", handler);
  }, []);

  const acknowledge = async (id: string) => {
    await apiFetch(`/api/v1/food-logs/${id}/acknowledge`, { method: "POST" });
    await loadData();
  };

  const unsentCount = logs.filter(isUnsent).length;
  const closeSheet = () => {
    setResuming(null);
    window.dispatchEvent(new CustomEvent("ss:food-logged"));
  };

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-lg font-semibold text-ink-primary">
          บันทึกอาหาร (Food Diary)
        </h1>
        <p className="text-xs text-ink-secondary">
          โหมดแสดงผล: {athlete?.nutrition_display_mode ?? "-"}
        </p>
      </div>

      {unsentCount > 0 && (
        <p className="rounded-xl bg-amber-soft border border-amber-warning/30 px-4 py-2.5 text-xs text-ink-primary">
          มี {unsentCount} มื้อที่ยังไม่ส่งให้นักโภชนาการ กด “ทำต่อ” เพื่อส่ง
        </p>
      )}

      {logs.length === 0 ? (
        <div className="bg-surface border border-border-subtle rounded-2xl p-6 text-center text-xs text-ink-secondary">
          ยังไม่มีรายการอาหารที่บันทึก
        </div>
      ) : (
        <div className="space-y-3">
          {logs.map((log) => (
            <div
              key={log.id}
              className="bg-surface border border-border-subtle rounded-2xl p-4 space-y-2.5"
            >
              <div className="flex items-start justify-between gap-2">
                <div>
                  <p className="text-sm font-semibold text-ink-primary">
                    {mealSlotLabel(log.meal_slot)}
                  </p>
                  <p className="text-[11px] text-ink-muted tabular-nums">
                    {log.log_date} · {log.input_method}
                  </p>
                </div>
                <StatusBadge
                  label={workflowStatusLabel(log)}
                  tone={log.is_clinically_verified ? "teal" : "amber"}
                />
              </div>

              {log.raw_athlete_input && (
                <p className="text-xs text-ink-secondary">
                  {log.raw_athlete_input}
                </p>
              )}

              {/* Respect Blind-Calorie display mode strictly */}
              {athlete?.nutrition_display_mode === "FULL_MACROS" &&
                !isUnsent(log) &&
                log.total_kcal !== null && (
                  <p className="text-xs font-medium text-ink-primary tabular-nums">
                    {Math.round(Number(log.total_kcal))} kcal · PRO{" "}
                    {Number(log.total_pro_g ?? 0).toFixed(0)}g · CHO{" "}
                    {Number(log.total_cho_g ?? 0).toFixed(0)}g · FAT{" "}
                    {Number(log.total_fat_g ?? 0).toFixed(0)}g
                  </p>
                )}

              {athlete?.nutrition_display_mode === "PORTION_BLOCKS" &&
                !isUnsent(log) &&
                log.total_pro_g !== null && (
                  <p className="text-xs font-medium text-ink-primary tabular-nums">
                    PRO {Number(log.total_pro_g).toFixed(0)}g · CHO{" "}
                    {Number(log.total_cho_g ?? 0).toFixed(0)}g (ซ่อน kcal)
                  </p>
                )}

              {log.totals_incomplete && !isUnsent(log) && (
                <p className="text-[11px] text-ink-muted">
                  ยอดรวมยังไม่ครบ มีอาหารที่รอนักโภชนาการเติมให้
                </p>
              )}

              {isUnsent(log) && (
                <button
                  type="button"
                  onClick={() => setResuming(log)}
                  className="px-3 py-1.5 rounded-lg bg-teal-primary text-white text-xs font-medium"
                >
                  ทำต่อ
                </button>
              )}

              {log.workflow_status === "FEEDBACK_SENT" && (
                <button
                  type="button"
                  onClick={() => void acknowledge(log.id)}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-teal-primary text-white text-xs font-medium"
                >
                  <CheckCircle2 className="w-3.5 h-3.5" />
                  รับทราบ
                </button>
              )}
            </div>
          ))}
        </div>
      )}
      {resuming && athlete && (
        <MealReviewSheet
          key={resuming.id}
          log={resuming}
          displayMode={athlete.nutrition_display_mode}
          canUseAI={aiStatus === "AVAILABLE"}
          onClose={closeSheet}
          onSent={closeSheet}
        />
      )}
    </div>
  );
}
