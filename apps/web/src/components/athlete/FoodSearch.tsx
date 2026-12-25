"use client";

import { useEffect, useState } from "react";
import { Plus, Search } from "lucide-react";
import { apiFetch } from "@/lib/api-client";
import type { DisplayMode, FoodItemOption } from "@/lib/food-log";

interface FoodSearchProps {
  displayMode: DisplayMode;
  onPick: (food: FoodItemOption) => void;
  /** Controlled when the parent also needs the text (voice input). */
  query: string;
  onQueryChange: (query: string) => void;
  /** Lists foods before anything is typed. */
  showInitial?: boolean;
  autoFocus?: boolean;
}

export function FoodSearch({
  displayMode,
  onPick,
  query,
  onQueryChange,
  showInitial = false,
  autoFocus = false,
}: FoodSearchProps) {
  const [results, setResults] = useState<FoodItemOption[] | null>(null);
  const [failed, setFailed] = useState(false);
  const active = showInitial || query.trim() !== "";

  useEffect(() => {
    if (!active) return;
    let stale = false;
    const timer = setTimeout(async () => {
      try {
        const res = await apiFetch<FoodItemOption[]>(
          `/api/v1/foods/search?q=${encodeURIComponent(query)}&limit=12`
        );
        if (stale) return;
        setResults(res);
        setFailed(false);
      } catch {
        if (!stale) setFailed(true);
      }
    }, 200);
    return () => {
      stale = true;
      clearTimeout(timer);
    };
  }, [active, query]);

  return (
    <div className="space-y-2">
      <div className="relative">
        <Search className="w-4 h-4 text-ink-muted absolute left-3 top-1/2 -translate-y-1/2" />
        <input
          type="search"
          autoFocus={autoFocus}
          value={query}
          onChange={(e) => onQueryChange(e.target.value)}
          placeholder="ค้นหาอาหารไทย เช่น กะเพรา, ข้าวสวย, อกไก่..."
          className="w-full pl-9 pr-3 py-2 rounded-lg border border-border-subtle text-sm"
        />
      </div>
      {active && (failed || results !== null) && (
        <div className="max-h-40 overflow-y-auto divide-y divide-border-subtle border border-border-subtle rounded-lg">
          {failed ? (
            <p className="px-3 py-2 text-xs text-red-alert">ค้นหาไม่สำเร็จ ลองพิมพ์ใหม่</p>
          ) : !results?.length ? (
            <p className="px-3 py-2 text-xs text-ink-muted">ไม่พบอาหารนี้</p>
          ) : (
            results.map((food) => {
              const serving = food.household_servings[0];
              return (
                <button
                  key={food.id}
                  type="button"
                  onClick={() => onPick(food)}
                  className="w-full px-3 py-2 text-left hover:bg-canvas flex items-center justify-between gap-2"
                >
                  <div className="min-w-0">
                    <p className="text-xs font-medium text-ink-primary truncate">
                      {food.name_th}
                    </p>
                    <p className="text-[11px] text-ink-muted">
                      {serving ? `1 ${serving.unit} (${serving.grams}g)` : "100g"}
                      {displayMode === "FULL_MACROS" &&
                        food.energy_kcal !== null &&
                        ` · ${Number(food.energy_kcal).toFixed(0)} kcal/100g`}
                    </p>
                  </div>
                  <Plus className="w-4 h-4 text-teal-primary shrink-0" />
                </button>
              );
            })
          )}
        </div>
      )}
    </div>
  );
}
