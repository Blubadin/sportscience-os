"use client";

import { CalendarDays } from "lucide-react";
import { EmptyModuleState } from "@/components/ui/EmptyModuleState";

export default function AthletePlanPreviewPage() {
  return (
    <div className="space-y-4">
      <h1 className="text-lg font-semibold text-ink-primary">
        แผนโภชนาการ (Meal Plan)
      </h1>
      <EmptyModuleState
        title="แผนโภชนาการตามช่วงฝึกซ้อม"
        description="ตารางอาหารแบบ Pre / Intra / Post-Training พร้อมระบบ Auto-Rescale ตามน้ำหนักตัวจะเปิดใช้งานใน Sprint 3"
        phaseLabel="Sprint 3 · Meal Plan Builder"
        schemaHint="nutrition_plans · nutrition_plan_meals"
        icon={<CalendarDays className="w-6 h-6" />}
      />
    </div>
  );
}
