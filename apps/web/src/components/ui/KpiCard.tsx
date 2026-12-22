import type { ReactNode } from "react";

interface KpiCardProps {
  label: string;
  value: string | number;
  hint?: string;
  accent?: "default" | "teal" | "amber" | "red";
  icon?: ReactNode;
}

const ACCENT_VALUE: Record<NonNullable<KpiCardProps["accent"]>, string> = {
  default: "text-ink-primary",
  teal: "text-teal-primary",
  amber: "text-amber-warning",
  red: "text-red-alert",
};

const ACCENT_RING: Record<NonNullable<KpiCardProps["accent"]>, string> = {
  default: "border-border-subtle",
  teal: "border-teal-primary/30",
  amber: "border-amber-warning/40 bg-amber-soft/35",
  red: "border-red-alert/35 bg-red-soft/35",
};

export function KpiCard({
  label,
  value,
  hint,
  accent = "default",
  icon,
}: KpiCardProps) {
  return (
    <div
      className={`bg-surface rounded-xl border p-5 flex items-start justify-between gap-3 ${ACCENT_RING[accent]}`}
    >
      <div className="space-y-1 min-w-0">
        <p className="text-xs font-medium text-ink-secondary truncate">{label}</p>
        <p className={`text-2xl font-semibold tabular-nums ${ACCENT_VALUE[accent]}`}>
          {value}
        </p>
        {hint && <p className="text-xs text-ink-muted">{hint}</p>}
      </div>
      {icon && (
        <div className="w-9 h-9 rounded-lg bg-canvas flex items-center justify-center text-navy-primary shrink-0">
          {icon}
        </div>
      )}
    </div>
  );
}
