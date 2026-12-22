"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import {
  ArrowLeft,
  CheckCircle2,
  Minus,
  Plus,
  Search,
  ZoomIn,
} from "lucide-react";
import { apiFetch, ApiError } from "@/lib/api-client";
import { StatusBadge } from "@/components/ui/StatusBadge";

interface FoodItemRef {
  id: string;
  name_th: string;
  energy_kcal: string;
  protein_g: string;
  carbs_g: string;
  fat_g: string;
  household_servings: Array<{ unit: string; grams: number }>;
}

interface SnapshotItem {
  food_item_id: string;
  name_th?: string;
  portion_g: number;
  unit_label?: string | null;
  servings_count?: number | null;
  kcal?: number;
  protein_g?: number;
  carbs_g?: number;
  fat_g?: number;
}

interface ReviewQueueItem {
  id: string;
  athlete_id: string;
  athlete_code: string | null;
  athlete_display_name: string | null;
  log_date: string;
  meal_slot: string;
  input_method: string;
  photo_urls: string[];
  raw_athlete_input: string | null;
  ai_confidence_score: string | null;
  clarification_qa: Record<string, unknown> | null;
  athlete_confirmed_items: SnapshotItem[] | null;
  total_kcal: string | null;
  total_pro_g: string | null;
  total_cho_g: string | null;
  total_fat_g: string | null;
}

const QUICK_CHIPS = [
  "เพิ่มข้าวสวยอีก 1 ทัพพีหลังซ้อมหนักครับ",
  "ปริมาณโปรตีนดีมาก รักษาสัดส่วนนี้ไว้",
  "ลดของทอด/น้ำมัน และดื่มน้ำเพิ่ม 500ml",
];

export default function SplitViewReviewPage() {
  const [queue, setQueue] = useState<ReviewQueueItem[]>([]);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [editableItems, setEditableItems] = useState<SnapshotItem[]>([]);
  const [feedback, setFeedback] = useState(QUICK_CHIPS[0]);
  const [swapQuery, setSwapQuery] = useState("");
  const [swapResults, setSwapResults] = useState<FoodItemRef[]>([]);
  const [zoomed, setZoomed] = useState(false);
  const [verifying, setVerifying] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadQueue = async () => {
    try {
      const res = await apiFetch<ReviewQueueItem[]>("/api/v1/nutrition/review-queue");
      setQueue(res);
      if (res.length > 0 && !res.some((r) => r.id === activeId)) {
        selectItem(res[0]);
      } else if (res.length === 0) {
        setActiveId(null);
        setEditableItems([]);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "โหลดคิวตรวจสอบไม่สำเร็จ");
    }
  };

  const selectItem = (item: ReviewQueueItem) => {
    setActiveId(item.id);
    setEditableItems(
      item.athlete_confirmed_items
        ? item.athlete_confirmed_items.map((i) => ({ ...i }))
        : []
    );
    setNotice(null);
    setError(null);
  };

  useEffect(() => {
    void loadQueue();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (!swapQuery.trim()) {
      setSwapResults([]);
      return;
    }
    void (async () => {
      const res = await apiFetch<FoodItemRef[]>(
        `/api/v1/foods/search?q=${encodeURIComponent(swapQuery)}&limit=6`
      );
      setSwapResults(res);
    })();
  }, [swapQuery]);

  const activeItem = queue.find((q) => q.id === activeId) ?? null;

  const adjustGrams = (idx: number, deltaG: number) => {
    setEditableItems((prev) => {
      const next = [...prev];
      const val = Math.max(10, Math.round(next[idx].portion_g + deltaG));
      next[idx] = { ...next[idx], portion_g: val };
      return next;
    });
  };

  const addFromSearch = (food: FoodItemRef) => {
    const firstServing = food.household_servings[0];
    setEditableItems((prev) => [
      ...prev,
      {
        food_item_id: food.id,
        name_th: food.name_th,
        portion_g: firstServing ? firstServing.grams : 100,
        unit_label: firstServing ? `1 ${firstServing.unit}` : "100g",
      },
    ]);
    setSwapQuery("");
  };

  const handleVerify = async () => {
    if (!activeItem || editableItems.length === 0) return;
    setVerifying(true);
    setError(null);
    try {
      await apiFetch(`/api/v1/food-logs/${activeItem.id}/verify`, {
        method: "POST",
        body: JSON.stringify({
          verified_items: editableItems.map((i) => ({
            food_item_id: i.food_item_id,
            portion_g: i.portion_g,
            unit_label: i.unit_label ?? null,
          })),
          feedback_note: feedback,
        }),
      });
      setNotice("ยืนยันรายการและส่ง Feedback เข้าแชทนักกีฬาเรียบร้อยแล้ว");
      await loadQueue();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "ยืนยันรายการไม่สำเร็จ");
    } finally {
      setVerifying(false);
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div className="flex items-center gap-3">
          <Link
            href="/nutrition"
            className="text-xs text-ink-secondary hover:text-ink-primary inline-flex items-center gap-1"
          >
            <ArrowLeft className="w-3.5 h-3.5" />
            กลับ
          </Link>
          <h1 className="text-lg font-semibold text-ink-primary">
            Split-View Food Diary Review
          </h1>
          <StatusBadge label={`${queue.length} รอตรวจ`} tone="amber" />
        </div>
      </div>

      {notice && (
        <div className="rounded-lg bg-teal-soft border border-teal-primary/25 px-4 py-2.5 text-xs text-teal-primary flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4" />
          {notice}
        </div>
      )}
      {error && (
        <div className="rounded-lg bg-red-soft border border-red-alert/25 px-4 py-2.5 text-xs text-red-alert">
          {error}
        </div>
      )}

      {/* 3-Pane Split View */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 min-h-[540px]">
        {/* Left Rail: Pending Queue */}
        <aside className="lg:col-span-3 bg-surface border border-border-subtle rounded-xl overflow-hidden flex flex-col">
          <div className="px-4 py-3 bg-canvas border-b border-border-subtle text-xs font-semibold text-ink-primary">
            คิวรอตรวจสอบ (DIETITIAN_REVIEW)
          </div>
          <div className="flex-1 overflow-y-auto divide-y divide-border-subtle">
            {queue.length === 0 ? (
              <p className="p-4 text-xs text-ink-muted text-center">
                ตรวจครบทั้งหมดแล้ว
              </p>
            ) : (
              queue.map((item) => (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => selectItem(item)}
                  className={`w-full text-left px-4 py-3 space-y-1 transition-colors ${
                    item.id === activeId
                      ? "bg-teal-soft/70 border-l-4 border-teal-primary"
                      : "hover:bg-canvas/60"
                  }`}
                >
                  <p className="text-xs font-semibold text-ink-primary truncate">
                    {item.athlete_display_name ?? item.athlete_code}
                  </p>
                  <div className="flex items-center justify-between text-[11px] text-ink-muted">
                    <span>{item.meal_slot}</span>
                    <span className="tabular-nums">{item.log_date}</span>
                  </div>
                </button>
              ))
            )}
          </div>
        </aside>

        {/* Center Pane: Photo & Athlete Context */}
        <section className="lg:col-span-4 bg-surface border border-border-subtle rounded-xl p-4 space-y-4">
          {!activeItem ? (
            <div className="h-full flex items-center justify-center text-xs text-ink-muted">
              เลือกรายการอาหารจากคิวทางซ้ายเพื่อตรวจสอบ
            </div>
          ) : (
            <>
              <div className="flex items-center justify-between">
                <div>
                  <p className="text-sm font-semibold text-ink-primary">
                    {activeItem.athlete_display_name ?? activeItem.athlete_code}
                  </p>
                  <p className="text-xs text-ink-muted">
                    {activeItem.meal_slot} · {activeItem.input_method}
                  </p>
                </div>
                {activeItem.ai_confidence_score && (
                  <StatusBadge
                    label={`AI ${(Number(activeItem.ai_confidence_score) * 100).toFixed(0)}%`}
                    tone={
                      Number(activeItem.ai_confidence_score) < 0.75
                        ? "amber"
                        : "teal"
                    }
                  />
                )}
              </div>

              {activeItem.photo_urls.length > 0 ? (
                <div className="relative rounded-xl overflow-hidden border border-border-subtle bg-canvas">
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img
                    src={activeItem.photo_urls[0]}
                    alt="Meal photo"
                    onClick={() => setZoomed((z) => !z)}
                    className={`w-full object-cover cursor-zoom-in transition-transform ${
                      zoomed ? "scale-125" : "h-56"
                    }`}
                  />
                  <button
                    type="button"
                    onClick={() => setZoomed((z) => !z)}
                    className="absolute bottom-2 right-2 bg-navy-primary/75 text-white p-1.5 rounded-lg"
                  >
                    <ZoomIn className="w-3.5 h-3.5" />
                  </button>
                </div>
              ) : (
                <div className="h-40 rounded-xl bg-canvas border border-dashed border-border-subtle flex items-center justify-center text-xs text-ink-muted">
                  ไม่มีภาพถ่ายแนบ (บันทึกด้วย {activeItem.input_method})
                </div>
              )}

              <div className="space-y-1.5">
                <p className="text-xs font-medium text-ink-secondary">
                  ข้อความ/เสียงที่นักกีฬาส่ง
                </p>
                <p className="text-xs bg-canvas rounded-lg p-3 text-ink-primary">
                  {activeItem.raw_athlete_input ?? "-"}
                </p>
              </div>

              {activeItem.clarification_qa &&
                Object.keys(activeItem.clarification_qa).length > 0 && (
                  <div className="space-y-1.5">
                    <p className="text-xs font-medium text-ink-secondary">
                      คำตอบ Clarification Q&A
                    </p>
                    <pre className="text-[11px] bg-canvas rounded-lg p-3 overflow-x-auto text-ink-secondary">
                      {JSON.stringify(activeItem.clarification_qa, null, 2)}
                    </pre>
                  </div>
                )}
            </>
          )}
        </section>

        {/* Right Pane: Verified Items Editor + Feedback CTA */}
        <section className="lg:col-span-5 bg-surface border border-border-subtle rounded-xl p-4 flex flex-col gap-4">
          {!activeItem ? (
            <div className="h-full flex items-center justify-center text-xs text-ink-muted">
              พร้อมตรวจแก้ปริมาณอาหารและส่งคำแนะนำ
            </div>
          ) : (
            <>
              <div className="space-y-2">
                <p className="text-xs font-semibold text-ink-primary">
                  รายการอาหารที่จะยืนยัน (verified_items)
                </p>
                <p className="text-[11px] text-ink-muted">
                  ข้อมูลต้นฉบับจาก AI และนักกีฬาจะถูกเก็บรักษาไว้ไม่ถูกเขียนทับ
                </p>
                <div className="space-y-2">
                  {editableItems.map((item, idx) => (
                    <div
                      key={`${item.food_item_id}-${idx}`}
                      className="flex items-center justify-between gap-2 bg-canvas rounded-lg px-3 py-2 text-xs"
                    >
                      <div className="min-w-0">
                        <p className="font-medium text-ink-primary truncate">
                          {item.name_th ?? item.food_item_id}
                        </p>
                        <p className="text-[11px] text-ink-muted tabular-nums">
                          {item.portion_g}g {item.unit_label ? `(${item.unit_label})` : ""}
                        </p>
                      </div>
                      <div className="flex items-center gap-1 shrink-0">
                        <button
                          type="button"
                          onClick={() => adjustGrams(idx, -30)}
                          className="w-7 h-7 rounded bg-surface border border-border-subtle flex items-center justify-center"
                          title="-30g (-0.5 ทัพพี)"
                        >
                          <Minus className="w-3.5 h-3.5" />
                        </button>
                        <button
                          type="button"
                          onClick={() => adjustGrams(idx, 30)}
                          className="w-7 h-7 rounded bg-surface border border-border-subtle flex items-center justify-center"
                          title="+30g (+0.5 ทัพพี)"
                        >
                          <Plus className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    </div>
                  ))}
                </div>

                {/* Add / Swap food from Thai DB */}
                <div className="relative pt-1">
                  <Search className="w-3.5 h-3.5 text-ink-muted absolute left-3 top-3.5" />
                  <input
                    value={swapQuery}
                    onChange={(e) => setSwapQuery(e.target.value)}
                    placeholder="เพิ่มอาหารจากฐานข้อมูลไทย..."
                    className="w-full pl-8 pr-3 py-2 rounded-lg border border-border-subtle text-xs"
                  />
                  {swapResults.length > 0 && (
                    <div className="mt-1 border border-border-subtle rounded-lg divide-y divide-border-subtle bg-surface max-h-36 overflow-y-auto">
                      {swapResults.map((food) => (
                        <button
                          key={food.id}
                          type="button"
                          onClick={() => addFromSearch(food)}
                          className="w-full text-left px-3 py-1.5 text-xs hover:bg-canvas flex items-center justify-between"
                        >
                          <span>{food.name_th}</span>
                          <Plus className="w-3.5 h-3.5 text-teal-primary" />
                        </button>
                      ))}
                    </div>
                  )}
                </div>
              </div>

              {/* Feedback Chips & Note */}
              <div className="space-y-2 mt-auto">
                <p className="text-xs font-semibold text-ink-primary">
                  ข้อความแนะนำ (Quick Templates)
                </p>
                <div className="flex flex-wrap gap-1.5">
                  {QUICK_CHIPS.map((chip) => (
                    <button
                      key={chip}
                      type="button"
                      onClick={() => setFeedback(chip)}
                      className="text-[11px] px-2.5 py-1 rounded-full bg-canvas hover:bg-teal-soft border border-border-subtle text-ink-secondary"
                    >
                      {chip}
                    </button>
                  ))}
                </div>
                <textarea
                  rows={3}
                  value={feedback}
                  onChange={(e) => setFeedback(e.target.value)}
                  className="w-full rounded-lg border border-border-subtle px-3 py-2 text-xs"
                />
                <button
                  type="button"
                  disabled={verifying || editableItems.length === 0}
                  onClick={() => void handleVerify()}
                  className="w-full py-2.5 rounded-xl bg-teal-primary hover:bg-teal-primary/90 text-white text-sm font-medium disabled:opacity-50"
                >
                  {verifying
                    ? "กำลังบันทึก..."
                    : "Verify & Send Feedback"}
                </button>
              </div>
            </>
          )}
        </section>
      </div>
    </div>
  );
}
