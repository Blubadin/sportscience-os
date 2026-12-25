"use client";

import { useState } from "react";
import { Sparkles, AlertCircle, CheckCircle2 } from "lucide-react";
import { apiFetch, ApiError } from "@/lib/api-client";
import { StatusBadge } from "@/components/ui/StatusBadge";

interface SummaryBullet {
  text: string;
  verified: boolean;
  citations: string[];
}

interface WeeklySummary {
  athlete_code: string;
  period_start: string;
  period_end: string;
  verified_food_logs: number;
  unverified_ai_food_logs: number;
  has_unverified_entries: boolean;
  bullets: SummaryBullet[];
  suggested_review: string;
}

export function WeeklyAISummaryCard({ athleteId }: { athleteId: string }) {
  const [summary, setSummary] = useState<WeeklySummary | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const generate = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await apiFetch<WeeklySummary>(
        `/api/v1/ai/athletes/${athleteId}/weekly-summary`,
        { method: "POST" }
      );
      setSummary(res);
    } catch (err) {
      if (err instanceof ApiError && err.status === 403) {
        setSummary(null);
        setError("คุณไม่มีสิทธิ์ดูสรุปรายงานโภชนาการรายสัปดาห์ของนักกีฬารายนี้");
      } else {
        setError(err instanceof ApiError ? err.message : "สร้างรายงานไม่สำเร็จ");
      }
    } finally {
      setLoading(false);
    }
  };

  return (
    <section className="bg-surface border border-border-subtle rounded-xl p-5 space-y-4">
      <div className="flex items-center justify-between gap-3 flex-wrap">
        <div className="flex items-center gap-2">
          <Sparkles className="w-4 h-4 text-teal-primary" />
          <h2 className="text-sm font-semibold text-ink-primary">
            AI Weekly Athlete Summary
          </h2>
          {summary?.has_unverified_entries && (
            <StatusBadge label="มีข้อมูล AI ยังไม่รับรอง" tone="amber" />
          )}
        </div>
        <button
          type="button"
          disabled={loading}
          onClick={() => void generate()}
          className="px-3.5 py-1.5 rounded-lg bg-navy-primary hover:bg-navy-hover text-white text-xs font-medium disabled:opacity-60"
        >
          {loading ? "กำลังสรุป..." : "สร้างสรุป 7 วัน"}
        </button>
      </div>

      {error && (
        <p className="text-xs text-red-alert bg-red-soft rounded-lg px-3 py-2">
          {error}
        </p>
      )}

      {!summary ? (
        <p className="text-xs text-ink-muted">
          สรุปข้อมูลบันทึกอาหาร 7 วันพร้อม Citation และระบุชัดระหว่างรายการที่นักโภชนาการรับรองแล้วกับ AI Estimated
        </p>
      ) : (
        <div className="space-y-3">
          <p className="text-[11px] text-ink-muted tabular-nums">
            {summary.athlete_code} · {summary.period_start} ถึง {summary.period_end}
          </p>
          <ul className="space-y-2">
            {summary.bullets.map((b, idx) => (
              <li
                key={idx}
                className="flex items-start gap-2 text-xs bg-canvas rounded-lg p-3"
              >
                {b.verified ? (
                  <CheckCircle2 className="w-4 h-4 text-teal-primary shrink-0 mt-0.5" />
                ) : (
                  <AlertCircle className="w-4 h-4 text-amber-warning shrink-0 mt-0.5" />
                )}
                <div className="space-y-1">
                  <p className="text-ink-primary">{b.text}</p>
                  <p className="text-[10px] text-ink-muted font-mono">
                    Citations: {b.citations.length} record(s)
                  </p>
                </div>
              </li>
            ))}
          </ul>
          <div className="rounded-lg bg-amber-soft border border-amber-warning/30 px-3.5 py-2.5 text-xs text-ink-primary">
            {summary.suggested_review}
          </div>
        </div>
      )}
    </section>
  );
}
