"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { ArrowRight, ClipboardList, FileBarChart2, UtensilsCrossed } from "lucide-react";
import { apiFetch } from "@/lib/api-client";
import { KpiCard } from "@/components/ui/KpiCard";

interface ReviewItem {
  id: string;
}

export default function NutritionWorkspacePage() {
  const [queueCount, setQueueCount] = useState(0);

  useEffect(() => {
    void (async () => {
      try {
        const res = await apiFetch<ReviewItem[]>("/api/v1/nutrition/review-queue");
        setQueueCount(res.length);
      } catch {
        setQueueCount(0);
      }
    })();
  }, []);

  return (
    <div className="space-y-6">
      <div className="flex items-end justify-between gap-4 flex-wrap">
        <div>
          <h1 className="text-xl font-semibold text-ink-primary">
            Nutrition Workspace
          </h1>
          <p className="text-sm text-ink-secondary">
            พื้นที่ทำงานหลักสำหรับนักโภชนาการกีฬา
          </p>
        </div>
        <Link
          href="/nutrition/review"
          className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-teal-primary text-white text-sm font-medium hover:bg-teal-primary/90"
        >
          เปิดคิวตรวจอาหาร (Split-View)
          <ArrowRight className="w-4 h-4" />
        </Link>
      </div>

      {/* Sub-navigation cards (4 sections from blueprint) */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <KpiCard
          label="รอตรวจ (DIETITIAN_REVIEW)"
          value={queueCount}
          hint="เรียงตามความเร่งด่วน"
          accent={queueCount > 0 ? "amber" : "teal"}
          icon={<ClipboardList className="w-4 h-4" />}
        />
        <Link
          href="/nutrition/review"
          className="bg-surface border border-border-subtle hover:border-teal-primary rounded-xl p-5 space-y-1.5 transition-colors"
        >
          <p className="text-sm font-semibold text-ink-primary">
            Food Diary Queue
          </p>
          <p className="text-xs text-ink-secondary">
            ตรวจอาหาร 3-Pane Split-View พร้อมส่ง Feedback เข้าแชททันที
          </p>
        </Link>
        <div className="bg-surface border border-dashed border-border-subtle rounded-xl p-5 space-y-1.5">
          <div className="flex items-center justify-between">
            <p className="text-sm font-semibold text-ink-primary">
              Meal Planning
            </p>
            <UtensilsCrossed className="w-4 h-4 text-ink-muted" />
          </div>
          <p className="text-xs text-ink-muted">
            Periodized Meal Plan Builder + Auto-Rescale (Sprint 3)
          </p>
        </div>
        <div className="bg-surface border border-dashed border-border-subtle rounded-xl p-5 space-y-1.5">
          <div className="flex items-center justify-between">
            <p className="text-sm font-semibold text-ink-primary">
              Nutrition Reports
            </p>
            <FileBarChart2 className="w-4 h-4 text-ink-muted" />
          </div>
          <p className="text-xs text-ink-muted">
            AI Weekly Summary พร้อม Citation (Sprint 3)
          </p>
        </div>
      </div>
    </div>
  );
}
