import { ApiError } from "@/lib/api-client";

export type DisplayMode = "FULL_MACROS" | "PORTION_BLOCKS" | "ADHERENCE_ONLY";

export interface FoodItemOption {
  id: string;
  name_th: string;
  name_en: string | null;
  source: string;
  /** Null when the athlete's display mode hides it. */
  energy_kcal: string | null;
  household_servings: Array<{ unit: string; grams: number }>;
}

export interface LoggedFood {
  food_item_id: string;
  name_th?: string;
  portion_g: number;
  unit_label?: string | null;
  fat_adjustment_g?: number;
}

export interface UnmatchedFood {
  label_th: string;
  portion_g: number;
  unit_label?: string | null;
  suggestions: Array<{ food_item_id: string; name_th: string }>;
}

export interface ClarificationQuestion {
  id: string;
  question_th: string;
  options: Array<{ label: string }>;
}

export interface AIRawOutput {
  matched_items?: LoggedFood[];
  unmatched_items?: UnmatchedFood[];
  clarification_questions?: ClarificationQuestion[];
}

export interface ClarificationQA {
  answers?: Array<{ question_th?: string; answer?: string }>;
  note?: string;
  unresolved_foods?: string[];
}

export interface FoodLog {
  id: string;
  athlete_id: string;
  log_date: string;
  meal_slot: string;
  input_method: string;
  photo_urls: string[];
  raw_athlete_input: string | null;
  workflow_status: string;
  is_clinically_verified: boolean;
  totals_incomplete: boolean;
  ai_raw_output: AIRawOutput | null;
  ai_confidence_score: string | null;
  clarification_qa: ClarificationQA | null;
  athlete_confirmed_items: LoggedFood[] | null;
  total_kcal: string | null;
  total_pro_g: string | null;
  total_cho_g: string | null;
  total_fat_g: string | null;
}

export type AIPhotoStatus = "AVAILABLE" | "OFF" | "AGE" | "CONSENT";

export const MEAL_SLOTS = [
  { value: "BREAKFAST", label: "มื้อเช้า" },
  { value: "MORNING_SNACK", label: "ของว่างเช้า" },
  { value: "LUNCH", label: "มื้อกลางวัน" },
  { value: "PRE_TRAINING", label: "ก่อนซ้อม (Pre)" },
  { value: "POST_TRAINING", label: "หลังซ้อม (Post)" },
  { value: "DINNER", label: "มื้อเย็น" },
  { value: "PRE_SLEEP", label: "ก่อนนอน" },
];

export function mealSlotLabel(slot: string): string {
  return MEAL_SLOTS.find((m) => m.value === slot)?.label ?? slot;
}

/** Logs the athlete started but has not sent to the dietitian yet. */
export function isUnsent(log: { workflow_status: string }): boolean {
  return ["SUBMITTED", "AI_PROCESSED", "NEEDS_CLARIFICATION"].includes(
    log.workflow_status
  );
}

export function workflowStatusLabel(log: { workflow_status: string }): string {
  if (isUnsent(log)) return "ยังไม่ส่ง";
  switch (log.workflow_status) {
    case "DIETITIAN_REVIEW":
      return "รอตรวจ";
    case "FEEDBACK_SENT":
      return "มีคำแนะนำใหม่";
    case "ATHLETE_ACKNOWLEDGED":
      return "รับทราบแล้ว";
    default:
      return log.workflow_status;
  }
}

/** Every failure ends with something the athlete can do next. */
export function aiErrorMessage(err: unknown): string {
  const manual = "เลือกอาหารเองด้านล่างได้เลย รูปยังอยู่";
  if (!(err instanceof ApiError)) return `เชื่อมต่อไม่ได้ ลองใหม่ หรือ${manual}`;
  switch (err.status) {
    case 403:
      return `ยังใช้ AI ไม่ได้ เพราะยังไม่ได้ยินยอมหรือไม่เข้าเงื่อนไข ${manual}`;
    case 404:
      return `ไม่พบรูปนี้ในระบบ ${manual}`;
    case 409:
      return "AI กำลังวิเคราะห์มื้อนี้อยู่ รอสักครู่แล้วกดลองใหม่";
    case 422:
      return `AI ไม่พบอาหารในรูป ${manual}`;
    case 429:
      return `วันนี้ใช้ AI ครบจำนวนแล้ว ${manual}`;
    case 504:
      return `AI ตอบช้าเกินไป ลองใหม่ หรือ${manual}`;
    default:
      return `AI ใช้งานไม่ได้ชั่วคราว ${manual}`;
  }
}
