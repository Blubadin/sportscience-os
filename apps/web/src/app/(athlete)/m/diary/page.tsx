"use client";

import { useEffect, useState } from "react";
import { CheckCircle2 } from "lucide-react";
import { apiFetch } from "@/lib/api-client";
import { StatusBadge } from "@/components/ui/StatusBadge";

interface AthleteBasic {
  id: string;
  nutrition_display_mode: "FULL_MACROS" | "PORTION_BLOCKS" | "ADHERENCE_ONLY";
}

interface FoodLogItem {
  id: string;
  log_date: string;
  meal_slot: string;
  input_method: string;
  raw_athlete_input: string | null;
  workflow_status: string;
  is_clinically_verified: boolean;
  total_kcal: string | null;
  total_pro_g: string | null;
  total_cho_g: string | null;
  total_fat_g: string | null;
}

export default function AthleteDiaryPage() {
  const [athlete, setAthlete] = useState<AthleteBasic | null>(null);
  const [logs, setLogs] = useState<FoodLogItem[]>([]);

  const loadData = async () => {
    const list = await apiFetch<AthleteBasic[]>("/api/v1/athletes");
    if (list.length === 0) return;
    setAthlete(list[0]);
    const res = await apiFetch<FoodLogItem[]>(`/api/v1/athletes/${list[0].id}/food-logs`);
    setLogs(res);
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
                    {log.meal_slot}
                  </p>
                  <p className="text-[11px] text-ink-muted tabular-nums">
                    {log.log_date} · {log.input_method}
                  </p>
                </div>
                <StatusBadge
                  label={log.workflow_status}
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
                log.total_kcal !== null && (
                  <p className="text-xs font-medium text-ink-primary tabular-nums">
                    {Math.round(Number(log.total_kcal))} kcal · PRO{" "}
                    {Number(log.total_pro_g ?? 0).toFixed(0)}g · CHO{" "}
                    {Number(log.total_cho_g ?? 0).toFixed(0)}g · FAT{" "}
                    {Number(log.total_fat_g ?? 0).toFixed(0)}g
                  </p>
                )}

              {athlete?.nutrition_display_mode === "PORTION_BLOCKS" &&
                log.total_pro_g !== null && (
                  <p className="text-xs font-medium text-ink-primary tabular-nums">
                    PRO {Number(log.total_pro_g).toFixed(0)}g · CHO{" "}
                    {Number(log.total_cho_g ?? 0).toFixed(0)}g (ซ่อน kcal)
                  </p>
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
    </div>
  );
}
