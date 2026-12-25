"use client";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import {
  ArrowLeft,
  BarChart3,
  Dumbbell,
  EyeOff,
  HeartPulse,
  MessageSquare,
  ShieldAlert,
  Utensils,
  Video,
} from "lucide-react";
import { apiFetch, ApiError } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-store";
import { EmptyModuleState } from "@/components/ui/EmptyModuleState";
import { CareTeamCard } from "@/components/athletes/CareTeamCard";
import { OverviewCrossModule } from "@/components/athletes/OverviewCrossModule";
import {
  StatusBadge,
  careStatusLabel,
  careStatusTone,
} from "@/components/ui/StatusBadge";

interface AthleteProfile {
  id: string;
  athlete_code: string;
  display_name: string;
  team_name: string | null;
  sport_type: string | null;
  position: string | null;
  care_status: string;
  nutrition_display_mode: "FULL_MACROS" | "PORTION_BLOCKS" | "ADHERENCE_ONLY";
  gamification_enabled: boolean;
  primary_dietitian_name: string | null;
  latest_anthropometry: {
    measured_at: string;
    height_cm: string | null;
    weight_kg: string;
    body_fat_pct: string | null;
    ffm_kg: string | null;
  } | null;
  has_active_coach_consent: boolean;
  allowed_tabs: string[];
  privacy_notice: string | null;
}

const TAB_META: Record<string, { label: string }> = {
  overview: { label: "Overview" },
  nutrition: { label: "Nutrition" },
  training: { label: "Training" },
  performance: { label: "Performance" },
  recovery: { label: "Recovery" },
  video: { label: "Video" },
  communication: { label: "Communication" },
};

const DISPLAY_MODE_OPTIONS = [
  { value: "FULL_MACROS", label: "Full Macros (แสดง kcal + กรัม)" },
  { value: "PORTION_BLOCKS", label: "Portion Blocks (ซ่อน kcal)" },
  { value: "ADHERENCE_ONLY", label: "Adherence Only (Blind-Calorie)" },
] as const;

export default function AthleteProfilePage() {
  const params = useParams<{ id: string }>();
  const { user } = useAuth();
  const [profile, setProfile] = useState<AthleteProfile | null>(null);
  const [activeTab, setActiveTab] = useState<string>("overview");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [updatingMode, setUpdatingMode] = useState(false);

  const canEditDisplayMode = user?.role === "SPORTS_DIETITIAN";

  useEffect(() => {
    void (async () => {
      try {
        const res = await apiFetch<AthleteProfile>(
          `/api/v1/athletes/${params.id}/profile`
        );
        setProfile(res);
        if (res.allowed_tabs.length > 0 && !res.allowed_tabs.includes(activeTab)) {
          setActiveTab(res.allowed_tabs[0]);
        }
      } catch (err) {
        setError(
          err instanceof ApiError
            ? err.message
            : "ไม่สามารถโหลดข้อมูลโปรไฟล์นักกีฬาได้"
        );
      } finally {
        setLoading(false);
      }
    })();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [params.id]);

  const handleDisplayModeChange = async (
    nextMode: AthleteProfile["nutrition_display_mode"]
  ) => {
    if (!profile) return;
    setUpdatingMode(true);
    try {
      const updated = await apiFetch<AthleteProfile>(
        `/api/v1/athletes/${profile.id}/display-mode`,
        {
          method: "PATCH",
          body: JSON.stringify({ nutrition_display_mode: nextMode }),
        }
      );
      setProfile(updated);
    } finally {
      setUpdatingMode(false);
    }
  };

  const handleToggleGamification = async () => {
    if (!profile) return;
    setUpdatingMode(true);
    try {
      await apiFetch(`/api/v1/athletes/${profile.id}/streak/settings`, {
        method: "PATCH",
        body: JSON.stringify({
          gamification_enabled: !profile.gamification_enabled,
        }),
      });
      setProfile({
        ...profile,
        gamification_enabled: !profile.gamification_enabled,
      });
    } finally {
      setUpdatingMode(false);
    }
  };

  if (loading) {
    return <div className="h-48 bg-surface rounded-xl animate-pulse" />;
  }

  if (error || !profile) {
    return (
      <div className="bg-red-soft border border-red-alert/25 rounded-xl p-6 text-sm text-red-alert">
        {error ?? "ไม่พบโปรไฟล์นักกีฬา"}
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Back link */}
      <Link
        href="/athletes"
        className="inline-flex items-center gap-1.5 text-xs text-ink-secondary hover:text-ink-primary"
      >
        <ArrowLeft className="w-3.5 h-3.5" />
        กลับหน้ารายชื่อนักกีฬา
      </Link>

      {/* Sticky Unified Athlete Header */}
      <section className="sticky top-0 z-10 bg-surface border border-border-subtle rounded-xl p-5 shadow-sm space-y-4">
        <div className="flex items-start justify-between gap-4 flex-wrap">
          <div className="space-y-1">
            <div className="flex items-center gap-2.5 flex-wrap">
              <h1 className="text-xl font-semibold text-ink-primary">
                {profile.display_name}
              </h1>
              <span className="text-xs font-mono px-2 py-0.5 rounded bg-canvas border border-border-subtle text-ink-secondary">
                {profile.athlete_code}
              </span>
              <StatusBadge
                label={careStatusLabel(profile.care_status)}
                tone={careStatusTone(profile.care_status)}
              />
            </div>
            <p className="text-xs text-ink-secondary">
              {profile.team_name ?? "ไม่ระบุทีม"} · {profile.position ?? "-"} ·
              น้ำหนักล่าสุด:{" "}
              <span className="font-semibold text-ink-primary tabular-nums">
                {profile.latest_anthropometry
                  ? `${profile.latest_anthropometry.weight_kg} kg`
                  : "-"}
              </span>
              {profile.latest_anthropometry && (
                <span className="text-ink-muted ml-1">
                  ({profile.latest_anthropometry.measured_at})
                </span>
              )}
              {profile.primary_dietitian_name && (
                <> · Dietitian: {profile.primary_dietitian_name}</>
              )}
            </p>
          </div>

          <div className="flex items-center gap-2.5 flex-wrap">
            {canEditDisplayMode ? (
              <>
                <div className="inline-flex items-center gap-2 bg-canvas border border-border-subtle rounded-lg px-2.5 py-1.5">
                  <EyeOff className="w-3.5 h-3.5 text-ink-muted" />
                  <select
                    aria-label="Blind-Calorie display mode"
                    value={profile.nutrition_display_mode}
                    disabled={updatingMode}
                    onChange={(e) =>
                      void handleDisplayModeChange(
                        e.target.value as AthleteProfile["nutrition_display_mode"]
                      )
                    }
                    className="bg-transparent text-xs font-medium text-ink-primary focus:outline-none"
                  >
                    {DISPLAY_MODE_OPTIONS.map((opt) => (
                      <option key={opt.value} value={opt.value}>
                        {opt.label}
                      </option>
                    ))}
                  </select>
                </div>
                <button
                  type="button"
                  disabled={updatingMode}
                  onClick={() => void handleToggleGamification()}
                  className={`text-xs font-medium px-3 py-1.5 rounded-lg border transition-colors ${
                    profile.gamification_enabled
                      ? "bg-teal-soft border-teal-primary/30 text-teal-primary"
                      : "bg-canvas border-border-subtle text-ink-secondary"
                  }`}
                >
                  {profile.gamification_enabled ? "Flame: เปิด" : "Flame: ปิด (Clinical)"}
                </button>
              </>
            ) : (
              <StatusBadge label={profile.nutrition_display_mode} tone="navy" />
            )}
          </div>
        </div>

        {profile.privacy_notice && (
          <div className="flex items-center gap-2 rounded-lg bg-amber-soft border border-amber-warning/30 px-3.5 py-2 text-xs text-ink-primary">
            <ShieldAlert className="w-4 h-4 text-amber-warning shrink-0" />
            <span>{profile.privacy_notice}</span>
          </div>
        )}

        {/* Role-Gated Tabs: render ONLY tabs returned by backend allowed_tabs */}
        <div className="flex items-center gap-1 border-t border-border-subtle pt-3 overflow-x-auto">
          {profile.allowed_tabs.map((tab) => {
            const meta = TAB_META[tab];
            if (!meta) return null;
            const isActive = activeTab === tab;
            return (
              <button
                key={tab}
                type="button"
                onClick={() => setActiveTab(tab)}
                className={`px-3.5 py-1.5 rounded-lg text-xs font-medium whitespace-nowrap transition-colors ${
                  isActive
                    ? "bg-navy-primary text-white"
                    : "text-ink-secondary hover:bg-canvas"
                }`}
              >
                {meta.label}
              </button>
            );
          })}
        </div>
      </section>

      {/* Active Tab Content */}
      {activeTab === "overview" && (
        <div className="space-y-5">
          {user?.role === "ORG_ADMIN" && <CareTeamCard athleteId={profile.id} />}
          <OverviewCrossModule athleteId={profile.id} />
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          <div className="bg-surface border border-border-subtle rounded-xl p-5 space-y-1">
            <p className="text-xs text-ink-muted">น้ำหนักล่าสุด</p>
            <p className="text-2xl font-semibold tabular-nums text-ink-primary">
              {profile.latest_anthropometry
                ? `${profile.latest_anthropometry.weight_kg} kg`
                : "-"}
            </p>
            <p className="text-xs text-ink-secondary">
              FFM:{" "}
              {profile.latest_anthropometry?.ffm_kg
                ? `${profile.latest_anthropometry.ffm_kg} kg`
                : "ยังไม่มีข้อมูล"}
            </p>
          </div>
          <div className="bg-surface border border-border-subtle rounded-xl p-5 space-y-1">
            <p className="text-xs text-ink-muted">PDPA Consent (Coach)</p>
            <p
              className={`text-lg font-semibold ${
                profile.has_active_coach_consent
                  ? "text-teal-primary"
                  : "text-amber-warning"
              }`}
            >
              {profile.has_active_coach_consent ? "อนุญาตแชร์สรุป" : "ยังไม่อนุญาต"}
            </p>
            <p className="text-xs text-ink-secondary">
              อาหารรายมื้อถูกแยกตาม Privacy Wall
            </p>
          </div>
          <div className="bg-surface border border-border-subtle rounded-xl p-5 space-y-1">
            <p className="text-xs text-ink-muted">Blind-Calorie Mode</p>
            <p className="text-sm font-semibold text-ink-primary mt-1">
              {profile.nutrition_display_mode}
            </p>
            <p className="text-xs text-ink-secondary">
              ปรับได้เฉพาะนักโภชนาการ
            </p>
          </div>
          <div className="bg-surface border border-border-subtle rounded-xl p-5 space-y-1">
            <p className="text-xs text-ink-muted">Gamification</p>
            <p className="text-lg font-semibold text-ink-primary">
              {profile.gamification_enabled ? "เปิดใช้งาน" : "ปิดไว้ (Clinical)"}
            </p>
            <p className="text-xs text-ink-secondary">
              Fueling Flame Engine (Asia/Bangkok)
            </p>
          </div>
        </div>
        </div>
      )}

      {activeTab === "nutrition" && (
        <EmptyModuleState
          title="Nutrition Food Diary & Review"
          description="ระบบบันทึกอาหาร 4 ช่องทาง, Split-View Review และ Meal Plan Builder จะเปิดใช้งานใน Sprint 2 และ Sprint 3"
          phaseLabel="Sprint 2 · Nutrition Core Loop"
          schemaHint="food_items (65 rows) · food_logs · nutrition_plans · hydration_logs"
          icon={<Utensils className="w-6 h-6" />}
        />
      )}

      {activeTab === "training" && (
        <EmptyModuleState
          title="Training Load (Foster sRPE & ACWR)"
          description="รองรับการบันทึกตารางฝึก คำนวณ sRPE อัตโนมัติ (generated column) และเชื่อมต่อ Estimated EEE เข้าสู่สมการ Energy Availability"
          schemaHint="training_sessions (srpe_load = duration_min * rpe_score)"
          icon={<Dumbbell className="w-6 h-6" />}
        />
      )}

      {activeTab === "performance" && (
        <EmptyModuleState
          title="Performance Testing"
          description="บันทึกผลทดสอบสมรรถภาพมาตรฐาน เช่น Handgrip, Sit-and-Reach, Reaction Time, CMJ, Sprint 20m และ Agility"
          schemaHint="performance_tests"
          icon={<BarChart3 className="w-6 h-6" />}
        />
      )}

      {activeTab === "recovery" && (
        <EmptyModuleState
          title="Recovery & GI Distress Monitoring"
          description="เช็กอินรายวัน 30 วินาที: ชั่วโมงการนอน, ความเมื่อยล้ากล้ามเนื้อ, ความล้า, อารมณ์ และธง GI Distress สำหรับนักโภชนาการ"
          schemaHint="recovery_logs"
          icon={<HeartPulse className="w-6 h-6" />}
        />
      )}

      {activeTab === "video" && (
        <EmptyModuleState
          title="Video Analysis (Sports Scout v2)"
          description="เชื่อมลิงก์วิเคราะห์วิดีโอแมตช์และภาระการแข่งขันจาก Sports Scout v2 ผ่าน Webhook API"
          phaseLabel="Phase 4 · Sprint 4"
          schemaHint="training_sessions.video_analysis_url · integration_api_keys"
          icon={<Video className="w-6 h-6" />}
        />
      )}

      {activeTab === "communication" && (
        <EmptyModuleState
          title="Real-Time Chat & Meal Feedback"
          description="แชทเชื่อมโยงการ์ดมื้ออาหารแบบ Real-time ผ่าน WebSocket และ Redis Pub/Sub จะเปิดใช้งานใน Sprint 2"
          phaseLabel="Sprint 2 · Communication"
          schemaHint="messages · notifications"
          icon={<MessageSquare className="w-6 h-6" />}
        />
      )}
    </div>
  );
}
