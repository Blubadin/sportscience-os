"use client";

import { useEffect, useState } from "react";
import {
  Bar,
  CartesianGrid,
  ComposedChart,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { apiFetch } from "@/lib/api-client";
import { StatusBadge } from "@/components/ui/StatusBadge";

interface CrossModuleData {
  days: number;
  nutrition_visibility: "FULL" | "MASKED" | "HIDDEN";
  nutrition_card: {
    avg_intake_kcal: number | null;
    ffm_kg: number | null;
    logged_meals_count: number;
  } | null;
  training_card: {
    acute_load_7d: number;
    chronic_load_28d_avg: number;
    acwr: number | null;
    total_eee_7d_kcal: number;
  };
  recovery_card: {
    avg_sleep_hours: number | null;
    gi_distress_events: number;
    checkins_count: number;
  };
  performance_card: {
    latest_tests: Array<{
      id: string;
      test_type: string;
      value: number;
      unit: string;
      test_date: string;
    }>;
  };
  timeline: Array<{
    date: string;
    label: string;
    intake_kcal: number | null;
    cho_g: number | null;
    srpe_load: number;
    eee_kcal: number;
    ea_kcal_per_kg_ffm: number | null;
    gi_distress_flag: boolean;
  }>;
}

export function OverviewCrossModule({ athleteId }: { athleteId: string }) {
  const [data, setData] = useState<CrossModuleData | null>(null);

  useEffect(() => {
    void (async () => {
      try {
        const res = await apiFetch<CrossModuleData>(
          `/api/v1/athletes/${athleteId}/cross-module-overview?days=14`
        );
        setData(res);
      } catch {
        setData(null);
      }
    })();
  }, [athleteId]);

  if (!data) {
    return (
      <div className="bg-surface border border-border-subtle rounded-xl p-6 text-xs text-ink-muted">
        กำลังโหลดภาพรวม Cross-Module 4 มิติ...
      </div>
    );
  }

  const showIntake = data.nutrition_visibility === "FULL";

  return (
    <div className="space-y-5">
      {/* 4 aligned domain cards — never collapsed into one opaque score */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="bg-surface border border-border-subtle rounded-xl p-4 space-y-1">
          <p className="text-xs text-ink-muted">Nutrition (14 วัน)</p>
          {data.nutrition_visibility === "HIDDEN" || !data.nutrition_card ? (
            <p className="text-sm font-medium text-ink-secondary pt-1">
              ไม่มีสิทธิ์ดูข้อมูลโภชนาการ
            </p>
          ) : data.nutrition_visibility === "MASKED" ? (
            <>
              <p className="text-xl font-semibold tabular-nums text-teal-primary">
                {data.nutrition_card.logged_meals_count} มื้อ
              </p>
              <p className="text-xs text-ink-secondary tabular-nums">
                บันทึกแล้ว (ซ่อนพลังงานตามโหมดแสดงผล)
              </p>
            </>
          ) : (
            <>
              <p className="text-xl font-semibold tabular-nums text-teal-primary">
                {Math.round(data.nutrition_card.avg_intake_kcal ?? 0)} kcal/d
              </p>
              <p className="text-xs text-ink-secondary tabular-nums">
                FFM: {data.nutrition_card.ffm_kg ?? "-"} kg · {data.nutrition_card.logged_meals_count} มื้อ
              </p>
            </>
          )}
        </div>
        <div className="bg-surface border border-border-subtle rounded-xl p-4 space-y-1">
          <p className="text-xs text-ink-muted">Training (ACWR)</p>
          <p className="text-xl font-semibold tabular-nums text-navy-primary">
            {data.training_card.acwr ?? "-"}
          </p>
          <p className="text-xs text-ink-secondary tabular-nums">
            7d sRPE: {data.training_card.acute_load_7d} · EEE {data.training_card.total_eee_7d_kcal} kcal
          </p>
        </div>
        <div className="bg-surface border border-border-subtle rounded-xl p-4 space-y-1">
          <p className="text-xs text-ink-muted">Recovery & GI</p>
          <p className="text-xl font-semibold tabular-nums text-ink-primary">
            {data.recovery_card.avg_sleep_hours ?? "-"} ชม.
          </p>
          <p className="text-xs text-ink-secondary">
            GI Distress: {data.recovery_card.gi_distress_events} ครั้ง
          </p>
        </div>
        <div className="bg-surface border border-border-subtle rounded-xl p-4 space-y-1">
          <p className="text-xs text-ink-muted">Performance ล่าสุด</p>
          {data.performance_card.latest_tests.length > 0 ? (
            <>
              <p className="text-xl font-semibold tabular-nums text-ink-primary">
                {data.performance_card.latest_tests[0].value}{" "}
                {data.performance_card.latest_tests[0].unit}
              </p>
              <p className="text-xs text-ink-secondary">
                {data.performance_card.latest_tests[0].test_type}
              </p>
            </>
          ) : (
            <p className="text-sm text-ink-muted mt-1">ยังไม่มีผลทดสอบ</p>
          )}
        </div>
      </div>

      {/* Dual-axis Intake vs sRPE/EEE (hides Intake bar & axis when HIDDEN/MASKED) */}
      <section className="bg-surface border border-border-subtle rounded-xl p-5 space-y-3">
        <div className="flex items-center justify-between flex-wrap gap-2">
          <div>
            <h3 className="text-sm font-semibold text-ink-primary">
              {showIntake
                ? "Cross-Module Trend: Intake (kcal) vs. Training Load (sRPE)"
                : "Cross-Module Trend: Training Load (sRPE)"}
            </h3>
            <p className="text-xs text-ink-muted">
              เปรียบเทียบข้อมูล 14 วันแบบแยกมิติ เพื่อการตัดสินใจโดยทีมสหวิชาชีพ
            </p>
          </div>
          <StatusBadge label="4-Axis View" tone="teal" />
        </div>
        <div className="h-60 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <ComposedChart data={data.timeline}>
              <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
              <XAxis dataKey="label" tick={{ fontSize: 11, fill: "#526071" }} />
              {showIntake && (
                <YAxis yAxisId="left" tick={{ fontSize: 11, fill: "#1C9D91" }} />
              )}
              <YAxis yAxisId="right" orientation="right" tick={{ fontSize: 11, fill: "#101C2B" }} />
              <Tooltip />
              {showIntake && (
                <Bar yAxisId="left" dataKey="intake_kcal" name="Intake (kcal)" fill="#1C9D91" radius={[4, 4, 0, 0]} />
              )}
              <Line yAxisId="right" type="monotone" dataKey="srpe_load" name="sRPE Load" stroke="#101C2B" strokeWidth={2} dot={{ r: 3 }} />
            </ComposedChart>
          </ResponsiveContainer>
        </div>
      </section>
    </div>
  );
}
