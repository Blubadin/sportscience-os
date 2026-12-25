"use client";

import { useState } from "react";
import { Sparkles } from "lucide-react";

interface ClarificationOption {
  label: string;
}

export interface ClarificationAnswer {
  question_id: string;
  option_index: number;
}

export interface ClarificationQuestion {
  id: string;
  question_th: string;
  options: ClarificationOption[];
}

interface ClarificationStepProps {
  questions: ClarificationQuestion[];
  /** Sends which option was tapped; the API works out its nutritional effect. */
  onComplete: (answers: ClarificationAnswer[]) => void;
}

export function ClarificationStep({
  questions,
  onComplete,
}: ClarificationStepProps) {
  const [selected, setSelected] = useState<Record<string, number>>({});

  if (questions.length === 0) return null;

  const handleConfirm = () => {
    onComplete(
      questions
        .slice(0, 2)
        .filter((q) => selected[q.id] !== undefined)
        .map((q) => ({ question_id: q.id, option_index: selected[q.id] }))
    );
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
            {q.options.map((opt, optionIndex) => {
              const active = selected[q.id] === optionIndex;
              return (
                <button
                  key={opt.label}
                  type="button"
                  onClick={() =>
                    setSelected((prev) => ({ ...prev, [q.id]: optionIndex }))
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
