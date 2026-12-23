"use client";

import { useEffect, useState } from "react";
import { Shield, Sparkles } from "lucide-react";
import { apiFetch } from "@/lib/api-client";
import { FuellyMascot, type FlameState } from "@/components/gamification/FuellyMascot";

interface StreakCalendarDay {
  date: string;
  label: string;
  qualified: boolean;
  frozen: boolean;
}

export interface StreakStatus {
  enabled: boolean;
  athlete_id: string;
  current_streak_days: number | null;
  longest_streak_days: number | null;
  flame_points: number | null;
  freeze_shields_count: number | null;
  flame_state: FlameState | null;
  today_qualified_actions: number | null;
  streak_min_logs_per_day: number | null;
  paused_until: string | null;
  calendar_7d: StreakCalendarDay[];
}

interface AthleteFlameCardProps {
  athleteId: string;
  refreshKey?: number;
}

const STATE_COPY: Record<FlameState, { title: string; badge: string; tone: string }> = {
  UNLIT: {
    title: "รอเติมไฟวันนี้",
    badge: "เริ่มต้นได้เลย",
    tone: "bg-canvas text-ink-secondary border-border-subtle",
  },
  IGNITED: {
    title: "ไฟติดแล้ว! ทำได้ดีมาก",
    badge: "On Streak",
    tone: "bg-amber-soft text-amber-warning border-amber-warning/30",
  },
  BLAZING: {
    title: "ไฟแรงต่อเนื่อง (Hot Streak)",
    badge: "BLAZING",
    tone: "bg-teal-soft text-teal-primary border-teal-primary/25",
  },
  AT_RISK: {
    title: "ไฟใกล้ดับวันนี้!",
    badge: "ก่อนเที่ยงคืน",
    tone: "bg-amber-soft text-amber-warning border-amber-warning/40",
  },
  FROZEN: {
    title: "พัก/แช่แข็งด้วยโล่กันไฟดับ",
    badge: "FROZEN",
    tone: "bg-teal-soft text-teal-primary border-teal-primary/25",
  },
  EXTINGUISHED: {
    title: "จุดไฟใหม่วันนี้กันนะครับ",
    badge: "เริ่มใหม่ได้เสมอ",
    tone: "bg-canvas text-ink-secondary border-border-subtle",
  },
};

export function AthleteFlameCard({ athleteId, refreshKey = 0 }: AthleteFlameCardProps) {
  const [streak, setStreak] = useState<StreakStatus | null>(null);

  useEffect(() => {
    void (async () => {
      try {
        const res = await apiFetch<StreakStatus>(`/api/v1/athletes/${athleteId}/streak`);
        setStreak(res);
      } catch {
        setStreak(null);
      }
    })();
  }, [athleteId, refreshKey]);

  // Clinical Opt-Out: completely hidden when disabled
  if (!streak || !streak.enabled) return null;

  const state: FlameState = streak.flame_state ?? "UNLIT";
  const copy = STATE_COPY[state];
  const todayActions = streak.today_qualified_actions ?? 0;
  const minActions = streak.streak_min_logs_per_day ?? 2;
  const pct = Math.min(100, Math.round((todayActions / Math.max(1, minActions)) * 100));

  return (
    <section className="bg-surface border border-border-subtle rounded-2xl p-4 space-y-3 shadow-sm">
      <div className="flex items-center gap-3">
        <div className="w-16 h-16 rounded-2xl bg-canvas flex items-center justify-center shrink-0">
          <FuellyMascot state={state} size={52} />
        </div>
        <div className="flex-1 min-w-0 space-y-1">
          <div className="flex items-center justify-between gap-2">
            <span className={`text-[10px] font-semibold px-2 py-0.5 rounded-full border ${copy.tone}`}>
              {copy.badge}
            </span>
            <span className="inline-flex items-center gap-1 text-[11px] font-medium text-ink-secondary tabular-nums">
              <Shield className="w-3.5 h-3.5 text-teal-primary" />
              {streak.freeze_shields_count ?? 0}/2 โล่
            </span>
          </div>
          <p className="text-sm font-semibold text-ink-primary truncate">
            {copy.title}
          </p>
          <div className="flex items-center gap-3 text-xs text-ink-secondary tabular-nums">
            <span className="font-semibold text-ink-primary">
              {streak.current_streak_days ?? 0} วันติด
            </span>
            <span className="inline-flex items-center gap-1 text-amber-warning font-medium">
              <Sparkles className="w-3 h-3" />
              {streak.flame_points ?? 0} pts
            </span>
          </div>
        </div>
      </div>

      {/* Today's progress bar */}
      <div className="space-y-1">
        <div className="flex items-center justify-between text-[11px] text-ink-muted tabular-nums">
          <span>เป้าหมายเติมไฟวันนี้</span>
          <span>
            {todayActions}/{minActions} กิจกรรม
          </span>
        </div>
        <div className="h-2 rounded-full bg-canvas overflow-hidden">
          <div
            className={`h-full rounded-full transition-all ${
              pct >= 100 ? "bg-teal-primary" : "bg-amber-warning"
            }`}
            style={{ width: `${pct}%` }}
          />
        </div>
      </div>

      {/* 7-day mini calendar */}
      {streak.calendar_7d.length > 0 && (
        <div className="grid grid-cols-7 gap-1 pt-1">
          {streak.calendar_7d.map((day) => (
            <div key={day.date} className="flex flex-col items-center gap-1">
              <div
                className={`w-6 h-6 rounded-full text-[10px] font-semibold flex items-center justify-center ${
                  day.frozen
                    ? "bg-teal-soft text-teal-primary border border-teal-primary/40"
                    : day.qualified
                      ? "bg-teal-primary text-white"
                      : "bg-canvas text-ink-muted border border-border-subtle"
                }`}
              >
                {day.qualified ? "✓" : day.frozen ? "❄" : "·"}
              </div>
              <span className="text-[10px] text-ink-muted">{day.label}</span>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
