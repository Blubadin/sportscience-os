"use client";

import { useEffect, useState, type ReactNode } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  BookOpen,
  CalendarDays,
  Home,
  MessageSquare,
  Plus,
  User,
} from "lucide-react";
import { useAuth } from "@/lib/auth-store";
import { apiFetch } from "@/lib/api-client";
import { FastFoodLogger } from "@/components/athlete/FastFoodLogger";

interface AthleteBasic {
  id: string;
  nutrition_display_mode: "FULL_MACROS" | "PORTION_BLOCKS" | "ADHERENCE_ONLY";
}

const BOTTOM_TABS = [
  { href: "/m/home", label: "Home", icon: Home },
  { href: "/m/diary", label: "Diary", icon: BookOpen },
  { href: "/m/plan", label: "Plan", icon: CalendarDays },
  { href: "/m/messages", label: "Messages", icon: MessageSquare },
  { href: "/m/profile", label: "Profile", icon: User },
];

export default function AthleteMobileLayout({
  children,
}: {
  children: ReactNode;
}) {
  const pathname = usePathname();
  const router = useRouter();
  const { user, loading } = useAuth();
  const [athlete, setAthlete] = useState<AthleteBasic | null>(null);
  const [loggerOpen, setLoggerOpen] = useState(false);

  useEffect(() => {
    if (!loading && !user) {
      router.replace("/login");
    }
  }, [loading, user, router]);

  useEffect(() => {
    if (!user) return;
    void (async () => {
      try {
        const list = await apiFetch<AthleteBasic[]>("/api/v1/athletes");
        if (list.length > 0) setAthlete(list[0]);
      } catch {
        // ignore
      }
    })();
  }, [user]);

  if (loading || !user) {
    return (
      <div className="min-h-screen bg-canvas flex items-center justify-center text-sm text-ink-secondary">
        กำลังโหลด...
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-slate-200/70 flex justify-center">
      {/* Mobile-First PWA viewport frame on desktop, full width on phone */}
      <div className="w-full max-w-md min-h-screen bg-canvas flex flex-col relative shadow-lg">
        <main className="flex-1 pb-28 px-4 pt-5 overflow-y-auto">
          {children}
        </main>

        {/* Prominent Teal FAB */}
        {athlete && !loggerOpen && (
          <button
            type="button"
            onClick={() => setLoggerOpen(true)}
            aria-label="บันทึกอาหาร"
            className="fixed bottom-20 right-4 sm:right-auto sm:left-1/2 sm:translate-x-[80px] z-30 inline-flex items-center gap-1.5 px-4 h-12 rounded-full bg-teal-primary hover:bg-teal-primary/90 text-white shadow-lg text-xs font-semibold transition-transform active:scale-95"
          >
            <Plus className="w-4 h-4" />
            บันทึกอาหาร
          </button>
        )}

        {/* Exact 5-Tab Bottom Navigation */}
        <nav className="fixed bottom-0 left-1/2 -translate-x-1/2 w-full max-w-md h-16 bg-surface border-t border-border-subtle grid grid-cols-5 z-20">
          {BOTTOM_TABS.map(({ href, label, icon: Icon }) => {
            const active = pathname === href;
            return (
              <Link
                key={href}
                href={href}
                className={`flex flex-col items-center justify-center gap-0.5 text-[11px] font-medium transition-colors ${
                  active ? "text-teal-primary" : "text-ink-muted"
                }`}
              >
                <Icon className="w-5 h-5" />
                <span>{label}</span>
              </Link>
            );
          })}
        </nav>

        {athlete && (
          <FastFoodLogger
            athleteId={athlete.id}
            displayMode={athlete.nutrition_display_mode}
            open={loggerOpen}
            onClose={() => setLoggerOpen(false)}
            onSaved={() => {
              if (typeof window !== "undefined") {
                window.dispatchEvent(new CustomEvent("ss:food-logged"));
              }
            }}
          />
        )}
      </div>
    </div>
  );
}
