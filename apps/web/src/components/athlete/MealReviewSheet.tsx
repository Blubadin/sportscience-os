"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { AlertTriangle, Loader2, Minus, Plus, Sparkles, Trash2, X } from "lucide-react";
import { apiFetch, ApiError } from "@/lib/api-client";
import {
  aiErrorMessage,
  mealSlotLabel,
  type DisplayMode,
  type FoodItemOption,
  type FoodLog,
  type LoggedFood,
  type UnmatchedFood,
} from "@/lib/food-log";
import { ClarificationStep } from "@/components/athlete/ClarificationStep";
import { FoodSearch } from "@/components/athlete/FoodSearch";

interface Totals {
  total_kcal: string | null;
  total_pro_g: string | null;
  total_cho_g: string | null;
  total_fat_g: string | null;
}

interface PendingFood extends UnmatchedFood {
  key: number;
}

interface MealReviewSheetProps {
  log: FoodLog;
  displayMode: DisplayMode;
  canUseAI: boolean;
  /** Start reading the photo right away. */
  autoAnalyze?: boolean;
  onClose: () => void;
  onSent: () => void;
}

const GRAM_STEP = 10;
const MAX_GRAMS = 5000;

/**
 * Finishes a meal that already exists on the server: AI reads the photo, the athlete
 * corrects it and sends it. When AI fails the same meal can still be completed by hand.
 */
export function MealReviewSheet({
  log: initialLog,
  displayMode,
  canUseAI,
  autoAnalyze = false,
  onClose,
  onSent,
}: MealReviewSheetProps) {
  const [log, setLog] = useState(initialLog);
  const [items, setItems] = useState<LoggedFood[]>(
    initialLog.athlete_confirmed_items ?? []
  );
  const [pending, setPending] = useState<PendingFood[]>(() => withKeys(initialLog));
  const [answers, setAnswers] = useState<Record<string, number>>({});
  const [note, setNote] = useState("");
  const [query, setQuery] = useState("");
  const [replacing, setReplacing] = useState<number | null>(null);
  const [analyzing, setAnalyzing] = useState(false);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [totals, setTotals] = useState<Totals | null>(null);
  const started = useRef(false);

  const analyzed = log.ai_raw_output !== null;
  const questions = log.ai_raw_output?.clarification_questions ?? [];

  const showResult = useCallback((result: FoodLog) => {
    setLog(result);
    setItems(result.athlete_confirmed_items ?? []);
    setPending(withKeys(result));
  }, []);

  const analyze = useCallback(async () => {
    setAnalyzing(true);
    setError(null);
    try {
      showResult(
        await apiFetch<FoodLog>(`/api/v1/ai/food-logs/${initialLog.id}/analyze`, {
          method: "POST",
        })
      );
    } catch (err) {
      // The first answer may have been saved although this page never received it.
      const latest = await apiFetch<FoodLog>(`/api/v1/food-logs/${initialLog.id}`).catch(
        () => null
      );
      if (latest?.ai_raw_output) showResult(latest);
      else setError(aiErrorMessage(err));
    } finally {
      setAnalyzing(false);
    }
  }, [initialLog.id, showResult]);

  useEffect(() => {
    if (!autoAnalyze || started.current) return;
    started.current = true;
    void analyze();
  }, [autoAnalyze, analyze]);

  const payload = JSON.stringify({
    athlete_confirmed_items: items.map((i) => ({
      food_item_id: i.food_item_id,
      portion_g: i.portion_g,
      unit_label: i.unit_label ?? null,
    })),
    clarification_answers: Object.entries(answers).map(([question_id, option_index]) => ({
      question_id,
      option_index,
    })),
    athlete_note: note.trim() || null,
    ...(analyzed ? { unresolved_foods: pending.map((p) => p.label_th) } : {}),
  });

  // The API does the maths, so this number is always the one that will be stored.
  useEffect(() => {
    if (displayMode === "ADHERENCE_ONLY" || analyzing || items.length === 0) {
      setTotals(null);
      return;
    }
    let stale = false;
    const timer = setTimeout(async () => {
      try {
        const res = await apiFetch<Totals>(`/api/v1/food-logs/${initialLog.id}/preview`, {
          method: "POST",
          body: payload,
        });
        if (!stale) setTotals(res);
      } catch {
        if (!stale) setTotals(null);
      }
    }, 250);
    return () => {
      stale = true;
      clearTimeout(timer);
    };
  }, [payload, displayMode, analyzing, items.length, initialLog.id]);

  const setGrams = (idx: number, grams: number) =>
    setItems((prev) =>
      prev.map((item, i) =>
        i === idx
          ? {
              ...item,
              portion_g: Math.min(MAX_GRAMS, Math.max(1, Math.round(grams) || 1)),
              unit_label: null, // "1 plate" is no longer true after editing grams
            }
          : item
      )
    );

  const resolvePending = (key: number, food?: { food_item_id: string; name_th: string }) => {
    const target = pending.find((p) => p.key === key);
    if (target && food) {
      setItems((prev) => [
        ...prev,
        { ...food, portion_g: target.portion_g, unit_label: target.unit_label },
      ]);
    }
    setPending((prev) => prev.filter((p) => p.key !== key));
    setReplacing(null);
    setQuery("");
  };

  const pickFromSearch = (food: FoodItemOption) => {
    const picked = { food_item_id: food.id, name_th: food.name_th };
    if (replacing !== null) {
      resolvePending(replacing, picked);
      return;
    }
    const serving = food.household_servings[0];
    setItems((prev) => [
      ...prev,
      {
        ...picked,
        portion_g: serving?.grams ?? 100,
        unit_label: serving ? `1 ${serving.unit}` : null,
      },
    ]);
    setQuery("");
  };

  const send = async () => {
    setSending(true);
    setError(null);
    try {
      await apiFetch(`/api/v1/food-logs/${initialLog.id}/confirm`, {
        method: "PATCH",
        body: payload,
      });
      onSent();
    } catch (err) {
      setError(
        err instanceof ApiError && err.status === 409
          ? "มื้อนี้ถูกส่งไปแล้ว ปิดหน้านี้แล้วดูที่ Diary"
          : "ส่งไม่สำเร็จ ข้อมูลยังอยู่ ลองกดส่งอีกครั้ง"
      );
      setSending(false);
    }
  };

  const replacingFood = pending.find((p) => p.key === replacing);
  const canSend =
    !analyzing &&
    !sending &&
    (items.length > 0 || pending.length > 0 || note.trim() !== "" || !!log.raw_athlete_input);

  return (
    <div className="fixed inset-0 z-50 bg-navy-primary/50 flex items-end justify-center">
      <div
        role="dialog"
        aria-modal="true"
        aria-label="ตรวจรายการอาหาร"
        className="w-full max-w-md bg-surface rounded-t-2xl max-h-[90vh] flex flex-col shadow-xl"
      >
        <div className="px-5 py-4 border-b border-border-subtle flex items-center justify-between">
          <div>
            <h2 className="text-base font-semibold text-ink-primary">ตรวจรายการอาหาร</h2>
            <p className="text-xs text-ink-muted">
              {mealSlotLabel(log.meal_slot)} · ปิดแล้วกลับมาทำต่อได้ที่ Diary
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="ปิด"
            className="p-1.5 rounded-lg hover:bg-canvas text-ink-secondary"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-5 space-y-4">
          {log.photo_urls[0] && (
            // eslint-disable-next-line @next/next/no-img-element
            <img
              src={log.photo_urls[0]}
              alt="รูปอาหารมื้อนี้"
              className="w-full h-40 object-cover rounded-xl border border-border-subtle bg-canvas"
            />
          )}

          {error && (
            <div
              role="alert"
              className="rounded-lg bg-red-soft border border-red-alert/25 px-3 py-2 text-xs text-red-alert"
            >
              {error}
            </div>
          )}

          {analyzing ? (
            <div
              role="status"
              className="py-8 flex flex-col items-center gap-2 text-xs text-ink-secondary"
            >
              <Loader2 className="w-6 h-6 text-teal-primary animate-spin" />
              AI กำลังอ่านรูป ใช้เวลาไม่กี่วินาที
            </div>
          ) : (
            <>
              {analyzed ? (
                <p className="flex items-start gap-1.5 text-xs text-ink-secondary">
                  <Sparkles className="w-4 h-4 text-teal-primary shrink-0" />
                  AI ช่วยอ่านจากรูป อาจผิดได้ ตรวจและแก้ก่อนส่ง
                </p>
              ) : (
                canUseAI &&
                log.photo_urls.length > 0 &&
                items.length === 0 && (
                  <button
                    type="button"
                    onClick={() => void analyze()}
                    className="w-full py-2.5 rounded-xl border border-teal-primary text-teal-primary text-sm font-medium inline-flex items-center justify-center gap-1.5"
                  >
                    <Sparkles className="w-4 h-4" />
                    {error ? "ให้ AI ลองอีกครั้ง" : "ให้ AI ช่วยอ่านรูป"}
                  </button>
                )
              )}

              {items.map((item, idx) => (
                <div
                  key={`${item.food_item_id}-${idx}`}
                  className="bg-canvas rounded-lg px-3 py-2.5 space-y-2"
                >
                  <div className="flex items-start justify-between gap-2">
                    <p className="text-sm font-medium text-ink-primary">{item.name_th}</p>
                    <button
                      type="button"
                      aria-label={`ลบ ${item.name_th ?? "รายการ"}`}
                      onClick={() => setItems((prev) => prev.filter((_, i) => i !== idx))}
                      className="p-1 text-ink-muted hover:text-red-alert"
                    >
                      <Trash2 className="w-4 h-4" />
                    </button>
                  </div>
                  <div className="flex items-center gap-1.5 text-xs text-ink-secondary">
                    <button
                      type="button"
                      aria-label={`ลด ${item.name_th ?? "รายการ"}`}
                      onClick={() => setGrams(idx, item.portion_g - GRAM_STEP)}
                      className="w-8 h-8 rounded-md bg-surface border border-border-subtle flex items-center justify-center"
                    >
                      <Minus className="w-3.5 h-3.5" />
                    </button>
                    <input
                      type="number"
                      inputMode="numeric"
                      min={1}
                      max={MAX_GRAMS}
                      aria-label={`ปริมาณ ${item.name_th ?? "รายการ"} (กรัม)`}
                      key={item.portion_g}
                      defaultValue={item.portion_g}
                      onBlur={(e) => {
                        const typed = Number(e.target.value);
                        if (typed > 0 && typed !== item.portion_g) setGrams(idx, typed);
                        else e.target.value = String(item.portion_g);
                      }}
                      className="w-16 h-8 text-center rounded-md border border-border-subtle tabular-nums"
                    />
                    <button
                      type="button"
                      aria-label={`เพิ่ม ${item.name_th ?? "รายการ"}`}
                      onClick={() => setGrams(idx, item.portion_g + GRAM_STEP)}
                      className="w-8 h-8 rounded-md bg-surface border border-border-subtle flex items-center justify-center"
                    >
                      <Plus className="w-3.5 h-3.5" />
                    </button>
                    <span>กรัม{item.unit_label ? ` (${item.unit_label})` : ""}</span>
                  </div>
                </div>
              ))}

              {pending.length > 0 && (
                <div className="rounded-xl bg-amber-soft border border-amber-warning/30 p-3.5 space-y-3">
                  <p className="flex items-start gap-1.5 text-xs font-medium text-ink-primary">
                    <AlertTriangle className="w-4 h-4 text-amber-warning shrink-0" />
                    AI เห็นอาหารเหล่านี้ แต่ไม่ตรงกับรายการในระบบ ช่วยเลือกให้หน่อย
                  </p>
                  {pending.map((p) => (
                    <div key={p.key} className="space-y-1.5">
                      <p className="text-sm font-medium text-ink-primary">
                        {p.label_th}{" "}
                        <span className="text-xs font-normal text-ink-secondary">
                          ประมาณ {Math.round(p.portion_g)} กรัม
                        </span>
                      </p>
                      <div className="flex flex-wrap gap-1.5">
                        {p.suggestions.map((s) => (
                          <button
                            key={s.food_item_id}
                            type="button"
                            onClick={() =>
                              resolvePending(p.key, {
                                food_item_id: s.food_item_id,
                                name_th: s.name_th,
                              })
                            }
                            className="text-xs px-3 py-2 rounded-lg border border-teal-primary/40 bg-surface text-teal-primary"
                          >
                            ใช้ {s.name_th}
                          </button>
                        ))}
                        <button
                          type="button"
                          onClick={() => {
                            setReplacing(p.key);
                            setQuery("");
                          }}
                          className="text-xs px-3 py-2 rounded-lg border border-border-subtle bg-surface text-ink-secondary"
                        >
                          ค้นหาเอง
                        </button>
                        <button
                          type="button"
                          onClick={() => resolvePending(p.key)}
                          className="text-xs px-3 py-2 rounded-lg border border-border-subtle bg-surface text-ink-secondary"
                        >
                          ไม่ได้กิน
                        </button>
                      </div>
                    </div>
                  ))}
                  <p className="text-[11px] text-ink-secondary">
                    ถ้าหาไม่เจอ ส่งได้เลย นักโภชนาการจะเติมให้ ระหว่างนี้ยอดรวมยังไม่ครบ
                  </p>
                </div>
              )}

              <div className="space-y-1.5">
                <p className="text-xs font-medium text-ink-primary">
                  {replacingFood ? (
                    <>
                      เลือกแทน “{replacingFood.label_th}”{" "}
                      <button
                        type="button"
                        onClick={() => setReplacing(null)}
                        className="text-teal-primary underline"
                      >
                        ยกเลิก
                      </button>
                    </>
                  ) : (
                    "เพิ่มอาหาร"
                  )}
                </p>
                <FoodSearch
                  key={replacing ?? "add"}
                  displayMode={displayMode}
                  query={query}
                  onQueryChange={setQuery}
                  onPick={pickFromSearch}
                  autoFocus={replacing !== null}
                />
              </div>

              {questions.length > 0 && (
                <ClarificationStep
                  questions={questions}
                  answers={answers}
                  onChange={setAnswers}
                />
              )}

              <label className="block space-y-1.5">
                <span className="text-xs font-medium text-ink-primary">
                  รายละเอียดเพิ่มเติมถึงนักโภชนาการ (ไม่บังคับ)
                </span>
                <textarea
                  rows={2}
                  maxLength={500}
                  value={note}
                  onChange={(e) => setNote(e.target.value)}
                  placeholder="เช่น ไม่ใส่น้ำตาล ใช้อกไก่"
                  className="w-full rounded-lg border border-border-subtle px-3 py-2 text-sm"
                />
              </label>
            </>
          )}
        </div>

        <div className="p-4 border-t border-border-subtle space-y-2">
          {totals && !analyzing && (
            <p className="text-right text-sm font-semibold text-ink-primary tabular-nums">
              {totals.total_kcal !== null && `${Math.round(Number(totals.total_kcal))} kcal · `}
              P {grams(totals.total_pro_g)} · C {grams(totals.total_cho_g)} · F{" "}
              {grams(totals.total_fat_g)}
              <span className="block text-[11px] font-normal text-ink-muted">
                {pending.length > 0
                  ? "ยังไม่ครบ มีอาหารที่ยังไม่ได้เลือก"
                  : "ค่าประมาณ รอนักโภชนาการตรวจ"}
              </span>
            </p>
          )}
          <button
            type="button"
            disabled={!canSend}
            onClick={() => void send()}
            className="w-full py-2.5 rounded-xl bg-teal-primary text-white text-sm font-medium disabled:opacity-50"
          >
            {sending ? "กำลังส่ง..." : "ยืนยันและส่งนักโภชนาการ"}
          </button>
        </div>
      </div>
    </div>
  );
}

function withKeys(log: FoodLog): PendingFood[] {
  return (log.ai_raw_output?.unmatched_items ?? []).map((u, key) => ({ ...u, key }));
}

function grams(value: string | null): string {
  return `${Number(value ?? 0).toFixed(0)}g`;
}
