type BadgeTone = "teal" | "amber" | "red" | "navy" | "muted";

interface StatusBadgeProps {
  label: string;
  tone?: BadgeTone;
}

const TONE_CLASSES: Record<BadgeTone, string> = {
  teal: "bg-teal-soft text-teal-primary border-teal-primary/20",
  amber: "bg-amber-soft text-amber-warning border-amber-warning/25",
  red: "bg-red-soft text-red-alert border-red-alert/20",
  navy: "bg-navy-primary/5 text-navy-primary border-navy-primary/15",
  muted: "bg-canvas text-ink-secondary border-border-subtle",
};

export function StatusBadge({ label, tone = "muted" }: StatusBadgeProps) {
  return (
    <span
      className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium border whitespace-nowrap ${TONE_CLASSES[tone]}`}
    >
      {label}
    </span>
  );
}

export function careStatusTone(status: string): BadgeTone {
  if (status === "ACTIVE") return "teal";
  if (status === "ATTENTION") return "amber";
  if (status === "INJURED") return "red";
  return "muted";
}

export function careStatusLabel(status: string): string {
  switch (status) {
    case "ACTIVE":
      return "ปกติ (On Track)";
    case "ATTENTION":
      return "ต้องติดตาม";
    case "INJURED":
      return "บาดเจ็บ";
    case "INACTIVE":
      return "พักใช้งาน";
    default:
      return status;
  }
}
