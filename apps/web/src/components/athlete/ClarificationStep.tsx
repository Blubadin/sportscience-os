"use client";

import type { ClarificationQuestion } from "@/lib/food-log";

interface ClarificationStepProps {
  questions: ClarificationQuestion[];
  /** Question id -> tapped option. The API works out its nutritional effect. */
  answers: Record<string, number>;
  onChange: (answers: Record<string, number>) => void;
}

export function ClarificationStep({
  questions,
  answers,
  onChange,
}: ClarificationStepProps) {
  const toggle = (id: string, option: number) => {
    const next = { ...answers };
    if (next[id] === option) delete next[id];
    else next[id] = option;
    onChange(next);
  };

  return (
    <div className="space-y-3">
      {questions.map((q) => (
        <fieldset key={q.id} className="space-y-1.5">
          <legend className="text-xs font-medium text-ink-primary">{q.question_th}</legend>
          <div className="flex flex-wrap gap-1.5">
            {q.options.map((opt, option) => {
              const active = answers[q.id] === option;
              return (
                <button
                  key={opt.label}
                  type="button"
                  aria-pressed={active}
                  onClick={() => toggle(q.id, option)}
                  className={`text-xs px-3 py-2 rounded-lg border transition-colors ${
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
        </fieldset>
      ))}
    </div>
  );
}
