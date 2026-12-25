"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { Dumbbell } from "lucide-react";
import { apiFetch } from "@/lib/api-client";
import { StatusBadge } from "@/components/ui/StatusBadge";

interface AthleteBasic {
  id: string;
  athlete_code: string;
  display_name: string;
  team_name: string | null;
}

interface TrainingSummary {
  acute_load_7d: number;
  chronic_load_28d_avg: number;
  acwr: number | null;
  total_eee_7d_kcal: number;
  sessions: Array<{
    id: string;
    session_date: string;
    session_type: string;
    duration_min: number;
    rpe_score: number | null;
    srpe_load: number | null;
    external_source: string | null;
  }>;
}

export default function TeamTrainingPage() {
  const [rows, setRows] = useState<Array<{ athlete: AthleteBasic; summary: TrainingSummary }>>([]);

  useEffect(() => {
    void (async () => {
      const athletes = await apiFetch<AthleteBasic[]>("/api/v1/athletes");
      const loaded = await Promise.all(
        athletes.map(async (athlete) => ({
          athlete,
          summary: await apiFetch<TrainingSummary>(
            `/api/v1/athletes/${athlete.id}/training-sessions?days=28`
          ),
        }))
      );
      setRows(loaded);
    })();
  }, []);

  return (
    <div className="space-y-6">
      <div className="flex items-center gap-3">
        <Dumbbell className="w-5 h-5 text-teal-primary" />
        <div>
          <h1 className="text-xl font-semibold text-ink-primary">
            Training Load (Foster sRPE & ACWR)
          </h1>
          <p className="text-sm text-ink-secondary">
            ภาระการฝึกระดับทีมและข้อมูลที่ซิงก์จาก Sports Scout v2
          </p>
        </div>
      </div>

      <div className="bg-surface border border-border-subtle rounded-xl overflow-hidden">
        <table className="w-full text-sm">
          <thead className="bg-canvas text-xs text-ink-secondary border-b border-border-subtle">
            <tr>
              <th className="text-left font-medium px-5 py-3">นักกีฬา</th>
              <th className="text-left font-medium px-4 py-3">ทีม</th>
              <th className="text-left font-medium px-4 py-3">7d Acute Load</th>
              <th className="text-left font-medium px-4 py-3">28d Chronic Avg</th>
              <th className="text-left font-medium px-4 py-3">ACWR</th>
              <th className="text-left font-medium px-4 py-3">7d EEE (kcal)</th>
              <th className="text-right font-medium px-5 py-3">โปรไฟล์</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border-subtle">
            {rows.map(({ athlete, summary }) => (
              <tr key={athlete.id}>
                <td className="px-5 py-3 font-medium text-ink-primary">
                  {athlete.display_name}
                </td>
                <td className="px-4 py-3 text-xs text-ink-secondary">
                  {athlete.team_name ?? "-"}
                </td>
                <td className="px-4 py-3 tabular-nums">{summary.acute_load_7d}</td>
                <td className="px-4 py-3 tabular-nums">{summary.chronic_load_28d_avg}</td>
                <td className="px-4 py-3">
                  <StatusBadge
                    label={summary.acwr !== null ? String(summary.acwr) : "-"}
                    tone={
                      summary.acwr === null
                        ? "muted"
                        : summary.acwr > 1.5
                          ? "red"
                          : summary.acwr > 1.3
                            ? "amber"
                            : "teal"
                    }
                  />
                </td>
                <td className="px-4 py-3 tabular-nums">{summary.total_eee_7d_kcal}</td>
                <td className="px-5 py-3 text-right">
                  <Link
                    href={`/athletes/${athlete.id}`}
                    className="text-xs font-medium text-teal-primary hover:underline"
                  >
                    เปิด
                  </Link>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
