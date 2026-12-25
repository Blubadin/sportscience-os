"use client";

import { useEffect, useState } from "react";
import { CalendarDays, Droplets } from "lucide-react";
import { apiFetch } from "@/lib/api-client";
import { StatusBadge } from "@/components/ui/StatusBadge";

interface AthleteBasic {
  id: string;
  nutrition_display_mode: string;
}

interface ActivePlan {
  id: string;
  title: string;
  day_type: string;
  version_number: number;
  target_kcal: string | null;
  target_cho_g_per_kg: string | null;
  target_pro_g_per_kg: string | null;
  target_fat_g_per_kg: string | null;
  target_fluid_ml: number;
  display_mode_applied: string | null;
  meals: Array<{
    id: string;
    meal_slot: string;
    dietitian_notes: string | null;
    items: Array<{
      name_th?: string;
      portion_g?: number;
      unit_label?: string | null;
      kcal?: number;
    }>;
  }>;
}

export default function AthletePlanPage() {
  const [plan, setPlan] = useState<ActivePlan | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    void (async () => {
      try {
        const list = await apiFetch<AthleteBasic[]>("/api/v1/athletes");
        if (list.length > 0) {
          const active = await apiFetch<ActivePlan | null>(
            `/api/v1/athletes/${list[0].id}/plans/active`
          );
          setPlan(active);
        }
      } finally {
        setLoading(false);
      }
    })();
  }, []);

  if (loading) {
    return <div className="h-40 bg-surface rounded-2xl animate-pulse" />;
  }

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h1 className="text-lg font-semibold text-ink-primary">
          แผนโภชนาการ (Meal Plan)
        </h1>
        {plan && <StatusBadge label={`v${plan.version_number} · ${plan.day_type}`} tone="teal" />}
      </div>

      {!plan ? (
        <div className="bg-surface border border-border-subtle rounded-2xl p-8 text-center space-y-2">
          <CalendarDays className="w-8 h-8 text-ink-muted mx-auto" />
          <p className="text-sm font-medium text-ink-primary">
            ยังไม่มีแผนโภชนาการที่เผยแพร่
          </p>
          <p className="text-xs text-ink-secondary">
            นักโภชนาการกีฬาจะจัดทำแผนให้เหมาะกับช่วงการฝึกซ้อมของคุณเร็วๆ นี้
          </p>
        </div>
      ) : (
        <div className="space-y-3">
          <div className="bg-navy-primary text-white rounded-2xl p-4 space-y-2">
            <p className="text-sm font-semibold">{plan.title}</p>
            <div className="flex items-center gap-4 text-xs text-slate-200 tabular-nums">
              {plan.target_kcal !== null && (
                <span>{Math.round(Number(plan.target_kcal))} kcal</span>
              )}
              <span className="inline-flex items-center gap-1">
                <Droplets className="w-3.5 h-3.5 text-teal-soft" />
                {plan.target_fluid_ml} ml
              </span>
            </div>
          </div>

          {plan.meals.map((meal) => (
            <div
              key={meal.id}
              className="bg-surface border border-border-subtle rounded-2xl p-4 space-y-2"
            >
              <p className="text-xs font-semibold text-ink-primary">
                {meal.meal_slot}
              </p>
              {meal.items.length === 0 ? (
                <p className="text-[11px] text-ink-muted">-</p>
              ) : (
                <ul className="space-y-1 text-xs text-ink-secondary">
                  {meal.items.map((it, idx) => (
                    <li key={idx} className="flex justify-between">
                      <span>{it.name_th ?? "-"}</span>
                      <span className="tabular-nums">
                        {it.unit_label ?? `${it.portion_g ?? 0}g`}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
