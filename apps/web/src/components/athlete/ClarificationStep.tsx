"use client";

import { useState } from "react";
import { Sparkles } from "lucide-react";

interface ClarificationOption {
  label: string;
  fat_delta_g?: number;
  multiplier?: number;
}

export interface ClarificationQuestion {
  id: string;
  question_th: string;
  options: ClarificationOption[];
}

interface ClarificationStepProps {
  questions: ClarificationQuestion[];
  onComplete: (answers: {
    portion_consumed: number;
    oil_usage_fat_delta_g: number;
    raw: Record<string, string>;
  }) => void;
}

export function ClarificationStep({
  questions,
  onComplete,
}: ClarificationStepProps) {
  const [selected, setSelected] = useState<Record<string, ClarificationOption>>({});

  if (questions.length === 0) return null;

  const handleConfirm = () => {
    const raw: Record<string, string> = {};
    let portion = 1.0;
    let fatDelta = 0.0;
    for (const q of questions.slice(0, 2)) {
      const opt = selected[q.id];
      if (!opt) continue;
      raw[q.id] = opt.label;
      if (opt.multiplier !== undefined) portion = opt.multiplier;
      if (opt.fat_delta_g !== undefined) fatDelta = opt.fat_delta_g;
    }
    onComplete({
      portion_consumed: portion,
      oil_usage_fat_delta_g: fatDelta,
      raw,
    });
  };

  return (
    <div className="space-y-3 rounded-xl bg-amber-soft/60 border border-amber-warning/30 p-3.5">
      <div className="flex items-center gap-2 text-xs font-semibold text-ink-primary">
        <Sparkles className="w-4 h-4 text-amber-warning" />
        <span>AI ขอคำยืนยันสั้นๆ (ไม่ต้องพิมพ์)</span>
      </div>
      {questions.slice(0, 2).map((q) => (
        <div key={q.id} className="space-y-1.5">
          <p className="text-xs font-medium text-ink-primary">{q.question_th}</p>
          <div className="flex flex-wrap gap-1.5">
            {q.options.map((opt) => {
              const active = selected[q.id]?.label === opt.label;
              return (
                <button
                  key={opt.label}
                  type="button"
                  onClick={() =>
                    setSelected((prev) => ({ ...prev, [q.id]: opt }))
                  }
                  className={`text-[11px] px-2.5 py-1.5 rounded-lg border transition-colors ${
                    active
                      ? "bg-teal-primary text-white border-teal-primary"
                      : "bg-surface text-ink-secondary border-border-subtle"
                  }`}
                >
                  {opt.label}
                </button>
              );
            })}
          </div>
        </div>
      ))}
      <button
        type="button"
        onClick={handleConfirm}
        className="w-full py-2 rounded-lg bg-navy-primary text-white text-xs font-medium"
      >
        ยืนยันคำตอบและส่งนักโภชนาการตรวจ
      </button>
    </div>
  );
}
