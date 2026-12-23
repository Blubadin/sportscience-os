"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  ArrowRight,
  ClipboardCheck,
  Flame,
  TrendingUp,
  Users,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { apiFetch, ApiError } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-store";
import { KpiCard } from "@/components/ui/KpiCard";
import {
  StatusBadge,
  careStatusLabel,
  careStatusTone,
} from "@/components/ui/StatusBadge";

interface OverviewResponse {
  kpis: {
    total_assigned_athletes: number;
    active_logging_rate_pct: number;
    pending_review_queue: number;
    at_risk_alerts: number;
  };
  compliance_trend: Array<{
    day_label: string;
    cho_pct: number;
    pro_pct: number;
  }>;
  attention_queue: Array<{
    id: string;
    athlete_id: string;
    athlete_code: string;
    display_name: string;
    severity: "RED" | "AMBER" | "INFO";
    category: string;
    message: string;
  }>;
  athlete_monitoring: Array<{
    athlete_id: string;
    athlete_code: string;
    display_name: string;
    team_name: string | null;
    day_type: string;
    food_log_progress: string;
    hydration_status: string;
    care_status: string;
    latest_weight_kg: string | null;
    nutrition_display_mode: string;
    gamification_enabled: boolean;
    current_streak_days: number | null;
    flame_state: string | null;
  }>;
}

export default function DietitianOverviewPage() {
  const { user } = useAuth();
  const [data, setData] = useState<OverviewResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [nudgeToast, setNudgeToast] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const sendNudge = async (athleteId: string) => {
    try {
      await apiFetch(`/api/v1/athletes/${athleteId}/streak/nudge`, {
        method: "POST",
        body: JSON.stringify({
          message: "เติมไฟวันนี้กันครับ! บันทึกมื้ออาหารหรือน้ำดื่มอีกนิดเพื่อรักษาสถิติ",
        }),
      });
      setNudgeToast("ส่งแรงเติมไฟให้นักกีฬาเรียบร้อยแล้ว");
    } catch (err) {
      setNudgeToast(
        err instanceof ApiError
          ? err.message
          : "ไม่สามารถส่งแรงเติมไฟได้"
      );
    } finally {
      setTimeout(() => setNudgeToast(null), 3500);
    }
  };

  useEffect(() => {
    void (async () => {
      try {
        const res = await apiFetch<OverviewResponse>(
          "/api/v1/dashboard/dietitian/overview"
        );
        setData(res);
      } catch (err) {
        setError(
          err instanceof ApiError
            ? err.message
            : "ไม่สามารถโหลดข้อมูลแดชบอร์ดได้"
        );
      } finally {
        setLoading(false);
      }
    })();
  }, []);

  if (loading) {
    return (
      <div className="space-y-4">
        <div className="h-8 w-64 bg-surface rounded-lg animate-pulse" />
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          {[1, 2, 3, 4].map((i) => (
            <div key={i} className="h-24 bg-surface rounded-xl animate-pulse" />
          ))}
        </div>
      </div>
    );
  }

  if (error || !data) {
    return (
      <div className="bg-red-soft border border-red-alert/25 rounded-xl p-6 text-sm text-red-alert">
        {error ?? "ไม่พบข้อมูลแดชบอร์ด"}
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {nudgeToast && (
        <div className="rounded-lg bg-teal-soft border border-teal-primary/30 px-4 py-2.5 text-xs font-medium text-teal-primary">
          {nudgeToast}
        </div>
      )}
      {/* Header */}
      <div className="flex items-end justify-between gap-4 flex-wrap">
        <div>
          <h1 className="text-xl font-semibold text-ink-primary">
            สวัสดี, {user?.full_name}
          </h1>
          <p className="text-sm text-ink-secondary">
            ภาพรวมการดูแลโภชนาการนักกีฬาและรายการที่ต้องติดตามวันนี้
          </p>
        </div>
        <Link
          href="/athletes"
          className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-teal-primary hover:bg-teal-primary/90 text-white text-sm font-medium transition-colors"
        >
          ดูรายชื่อนักกีฬา
          <ArrowRight className="w-4 h-4" />
        </Link>
      </div>

      {/* Top KPI Strip (4 Cards) */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <KpiCard
          label="นักกีฬาที่ดูแลทั้งหมด"
          value={data.kpis.total_assigned_athletes}
          hint="คนในระบบ"
          icon={<Users className="w-4 h-4" />}
        />
        <KpiCard
          label="อัตราการบันทึกอาหารวันนี้"
          value={`${data.kpis.active_logging_rate_pct}%`}
          hint="อัปเดตล่าสุดวันนี้"
          accent="teal"
          icon={<TrendingUp className="w-4 h-4" />}
        />
        <KpiCard
          label="คิวรอตรวจสอบ (Review)"
          value={data.kpis.pending_review_queue}
          hint="มื้ออาหารรอ Dietitian ตรวจ"
          accent={data.kpis.pending_review_queue > 0 ? "amber" : "default"}
          icon={<ClipboardCheck className="w-4 h-4" />}
        />
        <KpiCard
          label="แจ้งเตือนเสี่ยง (At-Risk)"
          value={data.kpis.at_risk_alerts}
          hint="LEA / ขาดน้ำ / ต้องติดตาม"
          accent={data.kpis.at_risk_alerts > 0 ? "red" : "default"}
          icon={<AlertTriangle className="w-4 h-4" />}
        />
      </div>

      {/* 2-Column Analytics Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Left: Compliance Trend */}
        <section className="lg:col-span-2 bg-surface border border-border-subtle rounded-xl p-5 space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-sm font-semibold text-ink-primary">
                แนวโน้มความสม่ำเสมอการบันทึก (7 วันล่าสุด)
              </h2>
              <p className="text-xs text-ink-muted">
                สัดส่วนนักกีฬาที่บันทึกอาหารในแต่ละวัน (%)
              </p>
            </div>
            <StatusBadge label="Live DB" tone="teal" />
          </div>
          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.compliance_trend}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis
                  dataKey="day_label"
                  tick={{ fill: "#526071", fontSize: 12 }}
                  axisLine={{ stroke: "#E2E8F0" }}
                />
                <YAxis
                  domain={[0, 100]}
                  tick={{ fill: "#526071", fontSize: 12 }}
                  axisLine={{ stroke: "#E2E8F0" }}
                  unit="%"
                />
                <Tooltip
                  contentStyle={{
                    borderRadius: "8px",
                    borderColor: "#E2E8F0",
                    fontSize: "12px",
                  }}
                />
                <Bar
                  dataKey="cho_pct"
                  name="อัตราการบันทึก (%)"
                  fill="#1C9D91"
                  radius={[6, 6, 0, 0]}
                />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </section>

        {/* Right: Attention Queue */}
        <section className="bg-surface border border-border-subtle rounded-xl p-5 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-ink-primary">
              Attention Queue
            </h2>
            <span className="text-xs text-ink-muted tabular-nums">
              {data.attention_queue.length} รายการ
            </span>
          </div>

          {data.attention_queue.length === 0 ? (
            <div className="rounded-lg bg-teal-soft/60 border border-teal-primary/20 p-4 text-xs text-teal-primary">
              ไม่มีรายการเร่งด่วนในขณะนี้ นักกีฬาทุกคนอยู่ในเกณฑ์ปกติ
            </div>
          ) : (
            <div className="space-y-2.5">
              {data.attention_queue.map((item) => (
                <div
                  key={item.id}
                  className="rounded-lg border border-border-subtle bg-canvas/50 p-3.5 space-y-2"
                >
                  <div className="flex items-center justify-between gap-2">
                    <Link
                      href={`/athletes/${item.athlete_id}`}
                      className="text-xs font-semibold text-ink-primary hover:text-teal-primary truncate"
                    >
                      {item.display_name}
                    </Link>
                    <StatusBadge
                      label={item.severity}
                      tone={item.severity === "RED" ? "red" : "amber"}
                    />
                  </div>
                  <p className="text-xs text-ink-secondary">{item.message}</p>
                  {user?.role === "SPORTS_DIETITIAN" && (
                    <button
                      type="button"
                      onClick={() => void sendNudge(item.athlete_id)}
                      className="inline-flex items-center gap-1 text-[11px] font-medium px-2.5 py-1 rounded-md bg-teal-soft text-teal-primary hover:bg-teal-primary hover:text-white transition-colors"
                    >
                      <Flame className="w-3 h-3" />
                      ส่งแรงเติมไฟ
                    </button>
                  )}
                </div>
              ))}
            </div>
          )}
        </section>
      </div>

      {/* Bottom Section: Athlete Monitoring Table */}
      <section className="bg-surface border border-border-subtle rounded-xl overflow-hidden">
        <div className="px-5 py-4 border-b border-border-subtle flex items-center justify-between">
          <h2 className="text-sm font-semibold text-ink-primary">
            Athlete Monitoring
          </h2>
          <span className="text-xs text-ink-muted tabular-nums">
            {data.athlete_monitoring.length} คน
          </span>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="bg-canvas text-xs text-ink-secondary border-b border-border-subtle">
              <tr>
                <th className="text-left font-medium px-5 py-3 whitespace-nowrap">นักกีฬา</th>
                <th className="text-left font-medium px-4 py-3 whitespace-nowrap">ทีม</th>
                <th className="text-left font-medium px-4 py-3 whitespace-nowrap">Day Type</th>
                <th className="text-left font-medium px-4 py-3 whitespace-nowrap">บันทึกวันนี้</th>
                <th className="text-left font-medium px-4 py-3 whitespace-nowrap">น้ำหนักล่าสุด</th>
                <th className="text-left font-medium px-4 py-3 whitespace-nowrap">Fueling Flame</th>
                <th className="text-left font-medium px-4 py-3 whitespace-nowrap">สถานะ</th>
                <th className="text-right font-medium px-5 py-3 whitespace-nowrap">จัดการ</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border-subtle">
              {data.athlete_monitoring.map((row) => (
                <tr key={row.athlete_id} className="hover:bg-canvas/40">
                  <td className="px-5 py-3 whitespace-nowrap">
                    <p className="font-medium text-ink-primary">
                      {row.display_name}
                    </p>
                    <p className="text-xs text-ink-muted font-mono">
                      {row.athlete_code}
                    </p>
                  </td>
                  <td className="px-4 py-3 text-xs text-ink-secondary whitespace-nowrap">
                    {row.team_name ?? "-"}
                  </td>
                  <td className="px-4 py-3 whitespace-nowrap">
                    <StatusBadge label={row.day_type} tone="navy" />
                  </td>
                  <td className="px-4 py-3 text-xs font-medium tabular-nums text-ink-primary whitespace-nowrap">
                    {row.food_log_progress}
                  </td>
                  <td className="px-4 py-3 text-xs tabular-nums text-ink-primary whitespace-nowrap">
                    {row.latest_weight_kg ? `${row.latest_weight_kg} kg` : "-"}
                  </td>
                  <td className="px-4 py-3 whitespace-nowrap">
                    {row.gamification_enabled && row.current_streak_days !== null ? (
                      <span
                        className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium tabular-nums border ${
                          row.flame_state === "BLAZING"
                            ? "bg-teal-soft text-teal-primary border-teal-primary/20"
                            : row.flame_state === "AT_RISK"
                              ? "bg-amber-soft text-amber-warning border-amber-warning/30"
                              : "bg-canvas text-ink-secondary border-border-subtle"
                        }`}
                      >
                        <Flame className="w-3 h-3" />
                        {row.current_streak_days}d
                      </span>
                    ) : (
                      <span className="text-xs text-ink-muted">ปิดไว้ (Clinical)</span>
                    )}
                  </td>
                  <td className="px-4 py-3 whitespace-nowrap">
                    <StatusBadge
                      label={careStatusLabel(row.care_status)}
                      tone={careStatusTone(row.care_status)}
                    />
                  </td>
                  <td className="px-5 py-3 text-right whitespace-nowrap">
                    <Link
                      href={`/athletes/${row.athlete_id}`}
                      className="text-xs font-medium text-teal-primary hover:underline whitespace-nowrap"
                    >
                      เปิดโปรไฟล์
                    </Link>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
