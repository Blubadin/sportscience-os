"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import {
  ArrowLeft,
  CheckCircle2,
  Copy,
  History,
  Plus,
  Search,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { apiFetch, ApiError } from "@/lib/api-client";
import { StatusBadge } from "@/components/ui/StatusBadge";

interface AthleteBasic {
  id: string;
  athlete_code: string;
  display_name: string;
  latest_weight_kg: string | null;
}

interface FoodItemRef {
  id: string;
  name_th: string;
  protein_g: string;
  carbs_g: string;
  fat_g: string;
  energy_kcal: string;
  household_servings: Array<{ unit: string; grams: number }>;
}

interface CalcTargets {
  target_cho_g_per_kg: number;
  target_pro_g_per_kg: number;
  target_fat_g_per_kg: number;
  target_cho_g: number;
  target_pro_g: number;
  target_fat_g: number;
  target_kcal: number;
  target_fluid_ml: number;
  focus: string;
}

interface BuilderItem {
  food_item_id: string;
  name_th: string;
  portion_g: number;
  servings_count: number;
  unit_name: string;
  kcal: number;
  protein_g: number;
  carbs_g: number;
  fat_g: number;
}

interface BuilderMeal {
  meal_slot: string;
  items: BuilderItem[];
}

interface PlanHistoryRow {
  id: string;
  title: string;
  version_number: number;
  status: string;
  day_type: string;
  reference_weight_kg: string;
  adjustment_reason: string | null;
  created_at: string;
}

const DAY_TYPES = [
  "REST",
  "LIGHT",
  "MODERATE",
  "HEAVY",
  "COMPETITION",
  "CARB_LOAD",
  "TRAVEL",
];
const MEAL_SLOTS = [
  "BREAKFAST",
  "LUNCH",
  "PRE_TRAINING",
  "POST_TRAINING",
  "DINNER",
];

export default function MealPlanBuilderPage() {
  const [athletes, setAthletes] = useState<AthleteBasic[]>([]);
  const [athleteId, setAthleteId] = useState("");
  const [copyTargetId, setCopyTargetId] = useState("");
  const [title, setTitle] = useState("แผนโภชนาการประจำวัน");
  const [seasonPhase, setSeasonPhase] = useState("IN_SEASON");
  const [dayType, setDayType] = useState("MODERATE");
  const [targets, setTargets] = useState<CalcTargets | null>(null);
  const [meals, setMeals] = useState<BuilderMeal[]>(
    MEAL_SLOTS.map((slot) => ({ meal_slot: slot, items: [] }))
  );
  const [activeSlot, setActiveSlot] = useState("BREAKFAST");
  const [foodQuery, setFoodQuery] = useState("");
  const [foodResults, setFoodResults] = useState<FoodItemRef[]>([]);
  const [history, setHistory] = useState<PlanHistoryRow[]>([]);
  const [historyOpen, setHistoryOpen] = useState(false);
  const [copyOpen, setCopyOpen] = useState(false);
  const [autoScale, setAutoScale] = useState(true);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const selectedAthlete = athletes.find((a) => a.id === athleteId);
  const refWeight = Number(selectedAthlete?.latest_weight_kg ?? 70);

  useEffect(() => {
    void (async () => {
      const list = await apiFetch<AthleteBasic[]>("/api/v1/athletes");
      setAthletes(list);
      if (list.length > 0) {
        setAthleteId(list[0].id);
        setCopyTargetId(list[1]?.id ?? list[0].id);
      }
    })();
  }, []);

  useEffect(() => {
    if (!athleteId) return;
    void (async () => {
      try {
        const [t, h] = await Promise.all([
          apiFetch<CalcTargets>(
            `/api/v1/nutrition/calc/targets?weight_kg=${refWeight}&day_type=${dayType}`
          ),
          apiFetch<PlanHistoryRow[]>(
            `/api/v1/athletes/${athleteId}/plans/history`
          ).catch((err) => {
            if (err instanceof ApiError && err.status === 403) {
              setError("คุณไม่มีสิทธิ์ดูแผนโภชนาการฉบับเต็มของนักกีฬารายนี้");
              return [] as PlanHistoryRow[];
            }
            throw err;
          }),
        ]);
        setTargets(t);
        setHistory(h);
      } catch (err) {
        setError(err instanceof ApiError ? err.message : "โหลดข้อมูลแผนไม่สำเร็จ");
      }
    })();
  }, [athleteId, dayType, refWeight]);

  useEffect(() => {
    if (!foodQuery.trim()) {
      setFoodResults([]);
      return;
    }
    void (async () => {
      const res = await apiFetch<FoodItemRef[]>(
        `/api/v1/foods/search?q=${encodeURIComponent(foodQuery)}&limit=8`
      );
      setFoodResults(res);
    })();
  }, [foodQuery]);

  const addFoodToSlot = (food: FoodItemRef) => {
    const s = food.household_servings[0] ?? { unit: "กรัม", grams: 100 };
    const factor = s.grams / 100;
    const newItem: BuilderItem = {
      food_item_id: food.id,
      name_th: food.name_th,
      portion_g: s.grams,
      servings_count: 1,
      unit_name: s.unit,
      kcal: Number(food.energy_kcal) * factor,
      protein_g: Number(food.protein_g) * factor,
      carbs_g: Number(food.carbs_g) * factor,
      fat_g: Number(food.fat_g) * factor,
    };
    setMeals((prev) =>
      prev.map((m) =>
        m.meal_slot === activeSlot ? { ...m, items: [...m.items, newItem] } : m
      )
    );
    setFoodQuery("");
  };

  const totals = meals.reduce(
    (acc, m) => {
      for (const it of m.items) {
        acc.kcal += it.kcal;
        acc.pro += it.protein_g;
        acc.cho += it.carbs_g;
        acc.fat += it.fat_g;
      }
      return acc;
    },
    { kcal: 0, pro: 0, cho: 0, fat: 0 }
  );

  const pacingData = meals.map((m) => ({
    slot: m.meal_slot.replace("_TRAINING", ""),
    protein_g: Math.round(
      m.items.reduce((s, it) => s + it.protein_g, 0) * 10
    ) / 10,
  }));

  const handlePublish = async () => {
    if (!athleteId) return;
    setSaving(true);
    setError(null);
    setNotice(null);
    try {
      await apiFetch("/api/v1/nutrition-plans", {
        method: "POST",
        body: JSON.stringify({
          athlete_id: athleteId,
          title,
          season_phase: seasonPhase,
          day_type: dayType,
          reference_weight_kg: refWeight,
          meals: meals.map((m, idx) => ({
            meal_slot: m.meal_slot,
            sort_order: idx,
            items: m.items.map((it) => ({
              food_item_id: it.food_item_id,
              portion_g: it.portion_g,
              servings_count: it.servings_count,
              unit_name: it.unit_name,
              unit_label: `${it.servings_count} ${it.unit_name}`,
            })),
          })),
        }),
      });
      setNotice("เผยแพร่แผนโภชนาการเวอร์ชันใหม่เรียบร้อยแล้ว");
      const h = await apiFetch<PlanHistoryRow[]>(
        `/api/v1/athletes/${athleteId}/plans/history`
      );
      setHistory(h);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "บันทึกแผนไม่สำเร็จ");
    } finally {
      setSaving(false);
    }
  };

  const handleCopy = async () => {
    if (history.length === 0 || !copyTargetId) return;
    try {
      await apiFetch(`/api/v1/nutrition-plans/${history[0].id}/copy`, {
        method: "POST",
        body: JSON.stringify({
          target_athlete_id: copyTargetId,
          auto_scale_by_weight: autoScale,
        }),
      });
      setCopyOpen(false);
      setNotice("คัดลอกแผนพร้อม Auto-Rescale เรียบร้อยแล้ว");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "คัดลอกแผนไม่สำเร็จ");
    }
  };

  return (
    <div className="space-y-5">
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
            Meal Plan Builder (Periodized g/kg)
          </h1>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setHistoryOpen((v) => !v)}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-border-subtle bg-surface text-xs font-medium text-ink-primary"
          >
            <History className="w-3.5 h-3.5" />
            ประวัติเวอร์ชัน ({history.length})
          </button>
          <button
            type="button"
            disabled={history.length === 0}
            onClick={() => setCopyOpen(true)}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-teal-primary/30 bg-teal-soft text-teal-primary text-xs font-medium disabled:opacity-50"
          >
            <Copy className="w-3.5 h-3.5" />
            Copy Plan
          </button>
          <button
            type="button"
            disabled={saving || !athleteId}
            onClick={() => void handlePublish()}
            className="px-4 py-1.5 rounded-lg bg-teal-primary text-white text-xs font-medium disabled:opacity-60"
          >
            {saving ? "กำลังเผยแพร่..." : "เผยแพร่แผน"}
          </button>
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

      {/* Selectors */}
      <div className="grid grid-cols-1 sm:grid-cols-4 gap-3 bg-surface border border-border-subtle rounded-xl p-4">
        <select
          value={athleteId}
          onChange={(e) => setAthleteId(e.target.value)}
          className="rounded-lg border border-border-subtle px-3 py-2 text-xs"
        >
          {athletes.map((a) => (
            <option key={a.id} value={a.id}>
              {a.display_name} ({a.latest_weight_kg ?? 70} kg)
            </option>
          ))}
        </select>
        <input
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          className="rounded-lg border border-border-subtle px-3 py-2 text-xs"
          placeholder="ชื่อแผนอาหาร"
        />
        <select
          value={seasonPhase}
          onChange={(e) => setSeasonPhase(e.target.value)}
          className="rounded-lg border border-border-subtle px-3 py-2 text-xs"
        >
          <option value="OFF_SEASON">OFF_SEASON</option>
          <option value="PRE_SEASON">PRE_SEASON</option>
          <option value="IN_SEASON">IN_SEASON</option>
          <option value="TAPER">TAPER</option>
          <option value="COMPETITION">COMPETITION</option>
        </select>
        <select
          value={dayType}
          onChange={(e) => setDayType(e.target.value)}
          className="rounded-lg border border-border-subtle px-3 py-2 text-xs"
        >
          {DAY_TYPES.map((dt) => (
            <option key={dt} value={dt}>
              {dt}
            </option>
          ))}
        </select>
      </div>

      {/* Sticky Live Target Bar */}
      {targets && (
        <div className="sticky top-0 z-10 bg-navy-primary text-white rounded-xl p-4 grid grid-cols-2 sm:grid-cols-5 gap-3 text-xs">
          <div>
            <p className="text-slate-300">kcal</p>
            <p className="font-semibold text-base tabular-nums">
              {Math.round(totals.kcal)} / {Math.round(targets.target_kcal)}
            </p>
          </div>
          <div>
            <p className="text-slate-300">CHO ({targets.target_cho_g_per_kg} g/kg)</p>
            <p className="font-semibold text-base tabular-nums text-teal-soft">
              {Math.round(totals.cho)} / {Math.round(targets.target_cho_g)}g
            </p>
          </div>
          <div>
            <p className="text-slate-300">PRO ({targets.target_pro_g_per_kg} g/kg)</p>
            <p className="font-semibold text-base tabular-nums text-amber-soft">
              {Math.round(totals.pro)} / {Math.round(targets.target_pro_g)}g
            </p>
          </div>
          <div>
            <p className="text-slate-300">FAT ({targets.target_fat_g_per_kg} g/kg)</p>
            <p className="font-semibold text-base tabular-nums">
              {Math.round(totals.fat)} / {Math.round(targets.target_fat_g)}g
            </p>
          </div>
          <div>
            <p className="text-slate-300">Fluid Target</p>
            <p className="font-semibold text-base tabular-nums">
              {targets.target_fluid_ml} ml
            </p>
          </div>
        </div>
      )}

      {/* Builder Grid + Protein Pacing */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        <div className="lg:col-span-8 space-y-4">
          {/* Slot selector + Thai Food search */}
          <div className="bg-surface border border-border-subtle rounded-xl p-4 space-y-3">
            <div className="flex flex-wrap gap-1.5">
              {MEAL_SLOTS.map((slot) => (
                <button
                  key={slot}
                  type="button"
                  onClick={() => setActiveSlot(slot)}
                  className={`px-3 py-1 rounded-lg text-xs font-medium ${
                    activeSlot === slot
                      ? "bg-teal-primary text-white"
                      : "bg-canvas text-ink-secondary"
                  }`}
                >
                  {slot}
                </button>
              ))}
            </div>
            <div className="relative">
              <Search className="w-4 h-4 text-ink-muted absolute left-3 top-2.5" />
              <input
                value={foodQuery}
                onChange={(e) => setFoodQuery(e.target.value)}
                placeholder={`เพิ่มอาหารเข้ามื้อ ${activeSlot} เช่น ข้าวสวย, อกไก่นึ่ง...`}
                className="w-full pl-9 pr-3 py-2 rounded-lg border border-border-subtle text-xs"
              />
            </div>
            {foodResults.length > 0 && (
              <div className="border border-border-subtle rounded-lg divide-y divide-border-subtle max-h-40 overflow-y-auto">
                {foodResults.map((food) => (
                  <button
                    key={food.id}
                    type="button"
                    onClick={() => addFoodToSlot(food)}
                    className="w-full px-3 py-2 text-left hover:bg-canvas text-xs flex items-center justify-between"
                  >
                    <span>
                      {food.name_th}{" "}
                      <span className="text-ink-muted">
                        ({Number(food.energy_kcal).toFixed(0)} kcal/100g)
                      </span>
                    </span>
                    <Plus className="w-4 h-4 text-teal-primary" />
                  </button>
                ))}
              </div>
            )}
          </div>

          {/* Meals list */}
          <div className="space-y-3">
            {meals.map((meal) => (
              <div
                key={meal.meal_slot}
                className="bg-surface border border-border-subtle rounded-xl p-4 space-y-2"
              >
                <div className="flex items-center justify-between">
                  <p className="text-xs font-semibold text-ink-primary">
                    {meal.meal_slot}
                  </p>
                  <span className="text-[11px] text-ink-muted tabular-nums">
                    {meal.items.length} รายการ
                  </span>
                </div>
                {meal.items.length === 0 ? (
                  <p className="text-[11px] text-ink-muted">ยังไม่มีอาหารในมื้อนี้</p>
                ) : (
                  <div className="divide-y divide-border-subtle">
                    {meal.items.map((it, idx) => (
                      <div
                        key={`${it.food_item_id}-${idx}`}
                        className="py-1.5 flex items-center justify-between text-xs"
                      >
                        <span>
                          {it.name_th} · {it.servings_count} {it.unit_name} ({it.portion_g}g)
                        </span>
                        <span className="text-ink-muted tabular-nums">
                          {Math.round(it.kcal)} kcal · PRO {it.protein_g.toFixed(1)}g
                        </span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>

        {/* Protein Pacing Chart */}
        <aside className="lg:col-span-4 space-y-4">
          <div className="bg-surface border border-border-subtle rounded-xl p-4 space-y-3">
            <h2 className="text-sm font-semibold text-ink-primary">
              Protein Pacing (g/มื้อ)
            </h2>
            <p className="text-[11px] text-ink-muted tabular-nums">
              เป้าหมายมื้อละ {(refWeight * 0.3).toFixed(0)}–{(refWeight * 0.4).toFixed(0)} g (0.3–0.4 g/kg)
            </p>
            <div className="h-52">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={pacingData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                  <XAxis dataKey="slot" tick={{ fontSize: 10, fill: "#526071" }} />
                  <YAxis tick={{ fontSize: 10, fill: "#526071" }} />
                  <Tooltip />
                  <Bar dataKey="protein_g" fill="#1C9D91" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          {historyOpen && (
            <div className="bg-surface border border-border-subtle rounded-xl p-4 space-y-2">
              <h3 className="text-xs font-semibold text-ink-primary">
                Immutable Version History
              </h3>
              {history.length === 0 ? (
                <p className="text-[11px] text-ink-muted">ยังไม่มีประวัติแผน</p>
              ) : (
                history.map((h) => (
                  <div
                    key={h.id}
                    className="p-2.5 rounded-lg bg-canvas text-xs space-y-1"
                  >
                    <div className="flex items-center justify-between">
                      <span className="font-medium">
                        v{h.version_number} · {h.day_type}
                      </span>
                      <StatusBadge
                        label={h.status}
                        tone={h.status === "ACTIVE" ? "teal" : "muted"}
                      />
                    </div>
                    {h.adjustment_reason && (
                      <p className="text-[11px] text-ink-secondary">
                        {h.adjustment_reason}
                      </p>
                    )}
                  </div>
                ))
              )}
            </div>
          )}
        </aside>
      </div>

      {/* Copy Plan Modal */}
      {copyOpen && (
        <div className="fixed inset-0 z-50 bg-navy-primary/50 flex items-center justify-center p-4">
          <div className="bg-surface rounded-xl p-6 max-w-sm w-full space-y-4 shadow-xl">
            <h3 className="text-base font-semibold text-ink-primary">
              Copy Plan with Auto-Rescaling
            </h3>
            <select
              value={copyTargetId}
              onChange={(e) => setCopyTargetId(e.target.value)}
              className="w-full rounded-lg border border-border-subtle px-3 py-2 text-sm"
            >
              {athletes.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.display_name} ({a.latest_weight_kg ?? 70} kg)
                </option>
              ))}
            </select>
            <label className="flex items-center gap-2 text-xs text-ink-primary">
              <input
                type="checkbox"
                checked={autoScale}
                onChange={(e) => setAutoScale(e.target.checked)}
                className="accent-teal-primary"
              />
              ปรับปริมาณอาหารตามสัดส่วนน้ำหนักตัวอัตโนมัติ (ปัดเป็น 0.5 ทัพพี)
            </label>
            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => setCopyOpen(false)}
                className="flex-1 py-2 rounded-lg border border-border-subtle text-xs"
              >
                ยกเลิก
              </button>
              <button
                type="button"
                onClick={() => void handleCopy()}
                className="flex-1 py-2 rounded-lg bg-teal-primary text-white text-xs font-medium"
              >
                ยืนยันคัดลอก
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
