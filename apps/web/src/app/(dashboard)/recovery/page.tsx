"use client";

import { useEffect, useState } from "react";
import { HeartPulse } from "lucide-react";
import { apiFetch } from "@/lib/api-client";
import { StatusBadge } from "@/components/ui/StatusBadge";

interface AthleteBasic {
  id: string;
  display_name: string;
}

interface RecoveryRow {
  id: string;
  log_date: string;
  sleep_hours: string | null;
  muscle_soreness: number | null;
  fatigue_score: number | null;
  gi_distress_flag: boolean | null;
}

export default function TeamRecoveryPage() {
  const [rows, setRows] = useState<Array<{ athlete: AthleteBasic; logs: RecoveryRow[] }>>([]);

  useEffect(() => {
    void (async () => {
      const athletes = await apiFetch<AthleteBasic[]>("/api/v1/athletes");
      const loaded = await Promise.all(
        athletes.map(async (athlete) => ({
          athlete,
          logs: await apiFetch<RecoveryRow[]>(
            `/api/v1/athletes/${athlete.id}/recovery-logs`
          ),
        }))
      );
      setRows(loaded);
    })();
  }, []);

  return (
    <div className="space-y-6">
      <div className="flex items-center gap-3">
        <HeartPulse className="w-5 h-5 text-teal-primary" />
        <div>
          <h1 className="text-xl font-semibold text-ink-primary">
            Recovery & GI Distress Monitoring
          </h1>
          <p className="text-sm text-ink-secondary">
            ติดตามการนอน ความเมื่อยล้ากล้ามเนื้อ และอาการทางเดินอาหารระดับทีม
          </p>
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {rows.map(({ athlete, logs }) => {
          const latest = logs[0];
          return (
            <div
              key={athlete.id}
              className="bg-surface border border-border-subtle rounded-xl p-5 flex items-center justify-between gap-3"
            >
              <div>
                <p className="text-sm font-semibold text-ink-primary">
                  {athlete.display_name}
                </p>
                {latest ? (
                  <p className="text-xs text-ink-secondary tabular-nums mt-0.5">
                    นอน {latest.sleep_hours ?? "-"} ชม. · เมื่อยล้า{" "}
                    {latest.muscle_soreness ?? "-"}/5 · {latest.log_date}
                  </p>
                ) : (
                  <p className="text-xs text-ink-muted mt-0.5">
                    ยังไม่มีเช็กอินการฟื้นฟู
                  </p>
                )}
              </div>
              {latest?.gi_distress_flag ? (
                <StatusBadge label="GI Distress" tone="amber" />
              ) : (
                <StatusBadge label={latest ? "ปกติ" : "รอข้อมูล"} tone={latest ? "teal" : "muted"} />
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
