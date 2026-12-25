"use client";

import { useEffect, useState } from "react";
import { BarChart3 } from "lucide-react";
import { apiFetch } from "@/lib/api-client";

interface AthleteBasic {
  id: string;
  athlete_code: string;
  display_name: string;
}

interface PerfTest {
  id: string;
  test_date: string;
  test_type: string;
  value: string;
  unit: string;
  percentile_norm: string | null;
}

export default function TeamPerformancePage() {
  const [rows, setRows] = useState<Array<{ athlete: AthleteBasic; tests: PerfTest[] }>>([]);

  useEffect(() => {
    void (async () => {
      const athletes = await apiFetch<AthleteBasic[]>("/api/v1/athletes");
      const loaded = await Promise.all(
        athletes.map(async (athlete) => ({
          athlete,
          tests: await apiFetch<PerfTest[]>(
            `/api/v1/athletes/${athlete.id}/performance-tests`
          ),
        }))
      );
      setRows(loaded);
    })();
  }, []);

  return (
    <div className="space-y-6">
      <div className="flex items-center gap-3">
        <BarChart3 className="w-5 h-5 text-teal-primary" />
        <div>
          <h1 className="text-xl font-semibold text-ink-primary">
            Performance Testing
          </h1>
          <p className="text-sm text-ink-secondary">
            ผลทดสอบสมรรถภาพมาตรฐานระดับทีม (CMJ, Handgrip, Sprint 20m, Agility)
          </p>
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {rows.map(({ athlete, tests }) => (
          <div
            key={athlete.id}
            className="bg-surface border border-border-subtle rounded-xl p-5 space-y-2"
          >
            <p className="text-sm font-semibold text-ink-primary">
              {athlete.display_name}
            </p>
            {tests.length === 0 ? (
              <p className="text-xs text-ink-muted">ยังไม่มีผลทดสอบที่บันทึก</p>
            ) : (
              <ul className="divide-y divide-border-subtle text-xs">
                {tests.slice(0, 4).map((t) => (
                  <li key={t.id} className="py-1.5 flex justify-between">
                    <span className="font-medium">{t.test_type}</span>
                    <span className="tabular-nums text-ink-secondary">
                      {t.value} {t.unit} ({t.test_date})
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
