import type { ReactNode } from "react";
import { StatusBadge } from "@/components/ui/StatusBadge";

interface EmptyModuleStateProps {
  title: string;
  description: string;
  phaseLabel?: string;
  schemaHint?: string;
  icon?: ReactNode;
}

export function EmptyModuleState({
  title,
  description,
  phaseLabel = "Phase 3 · Sprint 4",
  schemaHint,
  icon,
}: EmptyModuleStateProps) {
  return (
    <div className="bg-surface border border-dashed border-border-subtle rounded-xl p-10 text-center flex flex-col items-center gap-3">
      {icon && (
        <div className="w-12 h-12 rounded-xl bg-canvas text-navy-primary flex items-center justify-center">
          {icon}
        </div>
      )}
      <StatusBadge label={phaseLabel} tone="navy" />
      <h3 className="text-base font-semibold text-ink-primary">{title}</h3>
      <p className="text-sm text-ink-secondary max-w-md leading-relaxed">
        {description}
      </p>
      {schemaHint && (
        <p className="text-xs text-ink-muted font-mono bg-canvas px-3 py-1.5 rounded-lg border border-border-subtle mt-1">
          Schema พร้อมใช้งานแล้ว: {schemaHint}
        </p>
      )}
    </div>
  );
}
