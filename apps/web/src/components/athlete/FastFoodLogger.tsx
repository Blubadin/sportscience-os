"use client";

import { useEffect, useState } from "react";
import {
  Camera,
  CheckCircle2,
  Mic,
  Search,
  Type,
  X,
  Plus,
  Minus,
} from "lucide-react";
import { apiFetch, ApiError } from "@/lib/api-client";

export interface FoodItemOption {
  id: string;
  name_th: string;
  name_en: string | null;
  source: string;
  energy_kcal: string;
  protein_g: string;
  carbs_g: string;
  fat_g: string;
  household_servings: Array<{ unit: string; grams: number }>;
}

interface SelectedItem {
  food: FoodItemOption;
  servings_count: number;
  unit_label: string;
  grams_per_unit: number;
}

interface FastFoodLoggerProps {
  athleteId: string;
  displayMode: "FULL_MACROS" | "PORTION_BLOCKS" | "ADHERENCE_ONLY";
  open: boolean;
  onClose: () => void;
  onSaved: () => void;
}

const MEAL_SLOTS = [
  { value: "BREAKFAST", label: "มื้อเช้า" },
  { value: "MORNING_SNACK", label: "ของว่างเช้า" },
  { value: "LUNCH", label: "มื้อกลางวัน" },
  { value: "PRE_TRAINING", label: "ก่อนซ้อม (Pre)" },
  { value: "POST_TRAINING", label: "หลังซ้อม (Post)" },
  { value: "DINNER", label: "มื้อเย็น" },
  { value: "PRE_SLEEP", label: "ก่อนนอน" },
];

const MAX_PHOTOS = 5;

type Mode = "PHOTO" | "TEXT" | "VOICE" | "DB_SEARCH";

export function FastFoodLogger({
  athleteId,
  displayMode,
  open,
  onClose,
  onSaved,
}: FastFoodLoggerProps) {
  const [step, setStep] = useState<"INPUT" | "CONFIRM">("INPUT");
  const [mode, setMode] = useState<Mode>("DB_SEARCH");
  const [mealSlot, setMealSlot] = useState("LUNCH");
  const [query, setQuery] = useState("");
  const [rawText, setRawText] = useState("");
  const [results, setResults] = useState<FoodItemOption[]>([]);
  const [selected, setSelected] = useState<SelectedItem[]>([]);
  const [photoKeys, setPhotoKeys] = useState<string[]>([]);
  const [uploading, setUploading] = useState(false);
  const [listening, setListening] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    void (async () => {
      try {
        const res = await apiFetch<FoodItemOption[]>(
          `/api/v1/foods/search?q=${encodeURIComponent(query)}&limit=12`
        );
        setResults(res);
      } catch {
        // silent in modal search
      }
    })();
  }, [open, query]);

  if (!open) return null;

  const addFood = (food: FoodItemOption) => {
    const primary = food.household_servings[0] ?? { unit: "กรัม", grams: 100 };
    setSelected((prev) => {
      const idx = prev.findIndex((s) => s.food.id === food.id);
      if (idx >= 0) {
        const copy = [...prev];
        copy[idx] = { ...copy[idx], servings_count: copy[idx].servings_count + 0.5 };
        return copy;
      }
      return [
        ...prev,
        {
          food,
          servings_count: 1,
          unit_label: primary.unit,
          grams_per_unit: primary.grams,
        },
      ];
    });
  };

  const adjustServings = (idx: number, delta: number) => {
    setSelected((prev) => {
      const next = [...prev];
      const val = Math.round((next[idx].servings_count + delta) * 2) / 2;
      if (val <= 0) {
        next.splice(idx, 1);
      } else {
        next[idx] = { ...next[idx], servings_count: val };
      }
      return next;
    });
  };

  const handlePhotoUpload = async (file: File | undefined) => {
    if (!file) return;
    setUploading(true);
    setError(null);
    try {
      const form = new FormData();
      form.append("file", file);
      const res = await apiFetch<{ object_key: string; url: string }>(
        `/api/v1/athletes/${athleteId}/food-logs/upload-photo`,
        { method: "POST", body: form }
      );
      setPhotoKeys((prev) => [...prev, res.object_key]);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "อัปโหลดรูปภาพไม่สำเร็จ");
    } finally {
      setUploading(false);
    }
  };

  const handleVoiceInput = () => {
    type SpeechRecCtor = new () => {
      lang: string;
      interimResults: boolean;
      onresult: (event: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void;
      onend: () => void;
      onerror: () => void;
      start: () => void;
    };
    const w = window as unknown as {
      SpeechRecognition?: SpeechRecCtor;
      webkitSpeechRecognition?: SpeechRecCtor;
    };
    const SpeechRec = w.SpeechRecognition ?? w.webkitSpeechRecognition;
    if (!SpeechRec) {
      setError("เบราว์เซอร์นี้ไม่รองรับการสั่งงานด้วยเสียง (th-TH) กรุณาพิมพ์ข้อความแทน");
      return;
    }
    setError(null);
    setListening(true);
    const rec = new SpeechRec();
    rec.lang = "th-TH";
    rec.interimResults = false;
    rec.onresult = (event) => {
      const transcript = event.results[0]?.[0]?.transcript ?? "";
      if (transcript) {
        setRawText((prev) => (prev ? `${prev} ${transcript}` : transcript));
        setQuery(transcript);
      }
    };
    rec.onend = () => setListening(false);
    rec.onerror = () => setListening(false);
    rec.start();
  };

  const handleSubmit = async () => {
    setSubmitting(true);
    setError(null);
    try {
      const itemsPayload = selected.map((s) => ({
        food_item_id: s.food.id,
        portion_g: Math.round(s.servings_count * s.grams_per_unit),
        unit_label: `${s.servings_count} ${s.unit_label}`,
        servings_count: s.servings_count,
      }));

      const created = await apiFetch<{ id: string }>(
        `/api/v1/athletes/${athleteId}/food-logs`,
        {
          method: "POST",
          body: JSON.stringify({
            meal_slot: mealSlot,
            input_method: mode,
            raw_athlete_input: rawText || query || null,
            photo_keys: photoKeys,
            items: itemsPayload,
          }),
        }
      );

      // Immediately move to DIETITIAN_REVIEW upon Confirm Before Saving
      await apiFetch(`/api/v1/food-logs/${created.id}/confirm`, {
        method: "PATCH",
        body: JSON.stringify({
          athlete_confirmed_items: itemsPayload,
        }),
      });

      setSelected([]);
      setRawText("");
      setPhotoKeys([]);
      setStep("INPUT");
      onSaved();
      onClose();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "บันทึกอาหารไม่สำเร็จ");
    } finally {
      setSubmitting(false);
    }
  };

  const totalKcal = selected.reduce(
    (sum, s) =>
      sum +
      (Number(s.food.energy_kcal) * s.servings_count * s.grams_per_unit) / 100,
    0
  );

  return (
    <div className="fixed inset-0 z-50 bg-navy-primary/50 flex items-end justify-center">
      <div className="w-full max-w-md bg-surface rounded-t-2xl max-h-[90vh] flex flex-col shadow-xl">
        {/* Header */}
        <div className="px-5 py-4 border-b border-border-subtle flex items-center justify-between">
          <div>
            <h2 className="text-base font-semibold text-ink-primary">
              {step === "INPUT" ? "บันทึกอาหาร (Add Food)" : "ยืนยันก่อนส่ง (Confirm)"}
            </h2>
            <p className="text-xs text-ink-muted">
              เลือกได้ 4 ช่องทาง · ส่งตรงถึงนักโภชนาการ
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-lg hover:bg-canvas text-ink-secondary"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-5 space-y-4">
          {error && (
            <div className="rounded-lg bg-red-soft border border-red-alert/25 px-3 py-2 text-xs text-red-alert">
              {error}
            </div>
          )}

          {step === "INPUT" ? (
            <>
              {/* Meal Slot Selector */}
              <div className="space-y-1.5">
                <label className="text-xs font-medium text-ink-secondary">
                  ช่วงมื้ออาหาร
                </label>
                <select
                  value={mealSlot}
                  onChange={(e) => setMealSlot(e.target.value)}
                  className="w-full rounded-lg border border-border-subtle px-3 py-2 text-sm bg-canvas"
                >
                  {MEAL_SLOTS.map((m) => (
                    <option key={m.value} value={m.value}>
                      {m.label}
                    </option>
                  ))}
                </select>
              </div>

              {/* 4 Entry Buttons */}
              <div className="grid grid-cols-4 gap-2">
                {(
                  [
                    { key: "PHOTO", label: "ถ่ายภาพ", icon: Camera },
                    { key: "TEXT", label: "พิมพ์ชื่อ", icon: Type },
                    { key: "VOICE", label: "พูด", icon: Mic },
                    { key: "DB_SEARCH", label: "ค้นหา", icon: Search },
                  ] as const
                ).map(({ key, label, icon: Icon }) => (
                  <button
                    key={key}
                    type="button"
                    onClick={() => setMode(key)}
                    className={`flex flex-col items-center gap-1 py-2.5 rounded-xl border text-xs font-medium transition-colors ${
                      mode === key
                        ? "bg-teal-soft border-teal-primary text-teal-primary"
                        : "bg-canvas border-border-subtle text-ink-secondary"
                    }`}
                  >
                    <Icon className="w-4 h-4" />
                    {label}
                  </button>
                ))}
              </div>

              {mode === "PHOTO" && (
                <div className="rounded-xl border border-dashed border-border-subtle p-4 text-center space-y-2">
                  <label className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-navy-primary text-white text-xs font-medium cursor-pointer">
                    <Camera className="w-4 h-4" />
                    {uploading ? "กำลังอัปโหลด..." : "เลือกรูป / เปิดกล้อง"}
                    <input
                      type="file"
                      accept="image/jpeg,image/png,image/webp"
                      disabled={uploading || photoKeys.length >= MAX_PHOTOS}
                      capture="environment"
                      className="hidden"
                      onChange={(e) => void handlePhotoUpload(e.target.files?.[0])}
                    />
                  </label>
                  {photoKeys.length > 0 && (
                    <p className="text-xs text-teal-primary">
                      แนบรูปแล้ว {photoKeys.length} รูป
                    </p>
                  )}
                </div>
              )}

              {mode === "VOICE" && (
                <div className="rounded-xl bg-canvas border border-border-subtle p-4 flex items-center justify-between gap-3">
                  <div className="text-xs text-ink-secondary">
                    {listening
                      ? "กำลังฟังเสียงภาษาไทย (th-TH)..."
                      : "แตะปุ่มเพื่อพูดชื่อเมนูอาหาร เช่น ข้าวผัดกะเพราอกไก่"}
                  </div>
                  <button
                    type="button"
                    onClick={handleVoiceInput}
                    className={`p-3 rounded-full text-white ${
                      listening ? "bg-red-alert animate-pulse" : "bg-teal-primary"
                    }`}
                  >
                    <Mic className="w-4 h-4" />
                  </button>
                </div>
              )}

              {(mode === "TEXT" || mode === "VOICE") && (
                <textarea
                  rows={2}
                  value={rawText}
                  onChange={(e) => setRawText(e.target.value)}
                  placeholder="ระบุชื่ออาหารหรือรายละเอียดเพิ่มเติม เช่น ไม่ใส่หนัง ข้าว 2 ทัพพี..."
                  className="w-full rounded-lg border border-border-subtle px-3 py-2 text-sm"
                />
              )}

              {/* Search Thai food DB */}
              <div className="space-y-2">
                <div className="relative">
                  <Search className="w-4 h-4 text-ink-muted absolute left-3 top-1/2 -translate-y-1/2" />
                  <input
                    type="search"
                    value={query}
                    onChange={(e) => setQuery(e.target.value)}
                    placeholder="ค้นหาอาหารไทย เช่น กะเพรา, ข้าวสวย, อกไก่..."
                    className="w-full pl-9 pr-3 py-2 rounded-lg border border-border-subtle text-sm"
                  />
                </div>
                <div className="max-h-40 overflow-y-auto divide-y divide-border-subtle border border-border-subtle rounded-lg">
                  {results.map((food) => {
                    const serving = food.household_servings[0];
                    return (
                      <button
                        key={food.id}
                        type="button"
                        onClick={() => addFood(food)}
                        className="w-full px-3 py-2 text-left hover:bg-canvas flex items-center justify-between gap-2"
                      >
                        <div className="min-w-0">
                          <p className="text-xs font-medium text-ink-primary truncate">
                            {food.name_th}
                          </p>
                          <p className="text-[11px] text-ink-muted">
                            {serving ? `1 ${serving.unit} (${serving.grams}g)` : "100g"}
                            {displayMode === "FULL_MACROS" &&
                              ` · ${Number(food.energy_kcal).toFixed(0)} kcal/100g`}
                          </p>
                        </div>
                        <Plus className="w-4 h-4 text-teal-primary shrink-0" />
                      </button>
                    );
                  })}
                </div>
              </div>

              {/* Selected summary */}
              {selected.length > 0 && (
                <div className="space-y-2 pt-2">
                  <p className="text-xs font-semibold text-ink-primary">
                    รายการที่เลือก ({selected.length})
                  </p>
                  {selected.map((s, idx) => (
                    <div
                      key={s.food.id}
                      className="flex items-center justify-between gap-2 bg-canvas rounded-lg px-3 py-2"
                    >
                      <div className="min-w-0">
                        <p className="text-xs font-medium text-ink-primary truncate">
                          {s.food.name_th}
                        </p>
                        <p className="text-[11px] text-ink-muted tabular-nums">
                          {s.servings_count} {s.unit_label} (
                          {Math.round(s.servings_count * s.grams_per_unit)}g)
                        </p>
                      </div>
                      <div className="flex items-center gap-1.5 shrink-0">
                        <button
                          type="button"
                          onClick={() => adjustServings(idx, -0.5)}
                          className="w-7 h-7 rounded-md bg-surface border border-border-subtle flex items-center justify-center"
                        >
                          <Minus className="w-3.5 h-3.5" />
                        </button>
                        <button
                          type="button"
                          onClick={() => adjustServings(idx, 0.5)}
                          className="w-7 h-7 rounded-md bg-surface border border-border-subtle flex items-center justify-center"
                        >
                          <Plus className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </>
          ) : (
            <div className="space-y-4">
              <div className="rounded-xl bg-teal-soft/60 border border-teal-primary/20 p-4 flex items-center gap-3">
                <CheckCircle2 className="w-5 h-5 text-teal-primary shrink-0" />
                <div className="text-xs text-ink-primary">
                  ตรวจสอบรายการอาหารก่อนส่งให้นักโภชนาการกีฬาตรวจสอบ (สถานะจะเปลี่ยนเป็นรอตรวจ)
                </div>
              </div>
              <div className="divide-y divide-border-subtle border border-border-subtle rounded-xl">
                {selected.map((s) => (
                  <div
                    key={s.food.id}
                    className="px-4 py-2.5 flex items-center justify-between text-xs"
                  >
                    <span className="font-medium text-ink-primary">
                      {s.food.name_th}
                    </span>
                    <span className="text-ink-secondary tabular-nums">
                      {s.servings_count} {s.unit_label}
                    </span>
                  </div>
                ))}
                {selected.length === 0 && rawText && (
                  <div className="px-4 py-3 text-xs text-ink-secondary">
                    ข้อความที่บันทึก: {rawText}
                  </div>
                )}
              </div>
              {displayMode === "FULL_MACROS" && selected.length > 0 && (
                <p className="text-right text-sm font-semibold text-ink-primary tabular-nums">
                  พลังงานประมาณการ: {Math.round(totalKcal)} kcal (รอตรวจสอบ)
                </p>
              )}
            </div>
          )}
        </div>

        {/* Footer CTA */}
        <div className="p-4 border-t border-border-subtle flex gap-2">
          {step === "INPUT" ? (
            <button
              type="button"
              disabled={selected.length === 0 && !rawText && photoKeys.length === 0}
              onClick={() => setStep("CONFIRM")}
              className="w-full py-2.5 rounded-xl bg-teal-primary text-white text-sm font-medium disabled:opacity-50"
            >
              ถัดไป: ตรวจสอบก่อนส่ง
            </button>
          ) : (
            <>
              <button
                type="button"
                onClick={() => setStep("INPUT")}
                className="flex-1 py-2.5 rounded-xl border border-border-subtle text-sm text-ink-secondary"
              >
                แก้ไข
              </button>
              <button
                type="button"
                disabled={submitting}
                onClick={() => void handleSubmit()}
                className="flex-1 py-2.5 rounded-xl bg-teal-primary text-white text-sm font-medium disabled:opacity-60"
              >
                {submitting ? "กำลังส่ง..." : "ยืนยันส่งบันทึก"}
              </button>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
