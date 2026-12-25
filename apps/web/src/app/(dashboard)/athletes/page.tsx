"use client";

import { useEffect, useState, type FormEvent } from "react";
import Link from "next/link";
import { Plus, X, ArrowRight } from "lucide-react";
import { apiFetch, ApiError } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-store";
import {
  StatusBadge,
  careStatusLabel,
  careStatusTone,
} from "@/components/ui/StatusBadge";

interface TeamItem {
  id: string;
  name: string;
  sport_type: string;
}

interface AthleteItem {
  id: string;
  athlete_code: string;
  display_name: string;
  team_id: string | null;
  team_name: string | null;
  sport_type: string | null;
  position: string | null;
  care_status: string;
  nutrition_display_mode: string;
  latest_weight_kg: string | null;
  primary_dietitian_name: string | null;
}

export default function AthletesDirectoryPage() {
  const { user } = useAuth();
  const [athletes, setAthletes] = useState<AthleteItem[]>([]);
  const [teams, setTeams] = useState<TeamItem[]>([]);
  const [filterTeam, setFilterTeam] = useState("");
  const [filterStatus, setFilterStatus] = useState("");
  const [loading, setLoading] = useState(true);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  const [code, setCode] = useState("");
  const [teamId, setTeamId] = useState("");
  const [position, setPosition] = useState("");
  const [dob, setDob] = useState("2005-01-01");
  const [sex, setSex] = useState<"MALE" | "FEMALE">("MALE");
  const [weightKg, setWeightKg] = useState("65.0");
  const [heightCm, setHeightCm] = useState("175.0");

  const canCreate =
    user?.role === "ORG_ADMIN" || user?.role === "SPORTS_DIETITIAN";

  const loadData = async () => {
    setLoading(true);
    try {
      const qs = new URLSearchParams();
      if (filterTeam) qs.set("team_id", filterTeam);
      if (filterStatus) qs.set("care_status", filterStatus);
      const [athList, teamList] = await Promise.all([
        apiFetch<AthleteItem[]>(
          `/api/v1/athletes${qs.toString() ? `?${qs.toString()}` : ""}`
        ),
        apiFetch<TeamItem[]>("/api/v1/teams"),
      ]);
      setAthletes(athList);
      setTeams(teamList);
      if (!teamId && teamList.length > 0) setTeamId(teamList[0].id);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadData();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [filterTeam, filterStatus]);

  // AI provider terms require every athlete on the platform to be an adult.
  const latestAdultBirthDate = () => {
    const d = new Date();
    d.setFullYear(d.getFullYear() - 18);
    return d.toLocaleDateString("en-CA");
  };

  const handleCreate = async (e: FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setFormError(null);
    try {
      await apiFetch("/api/v1/athletes", {
        method: "POST",
        body: JSON.stringify({
          athlete_code: code.trim(),
          team_id: teamId || null,
          position: position.trim() || null,
          date_of_birth: dob,
          biological_sex: sex,
          care_status: "ACTIVE",
          nutrition_display_mode: "FULL_MACROS",
          gamification_enabled: true,
          initial_anthropometry: {
            measured_at: new Date().toISOString().slice(0, 10),
            weight_kg: Number(weightKg),
            height_cm: Number(heightCm),
            method: "INBODY",
          },
        }),
      });
      setCode("");
      setPosition("");
      setDrawerOpen(false);
      await loadData();
    } catch (err) {
      setFormError(
        err instanceof ApiError ? err.message : "เพิ่มนักกีฬาไม่สำเร็จ"
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex items-end justify-between gap-4 flex-wrap">
        <div>
          <h1 className="text-xl font-semibold text-ink-primary">
            รายชื่อนักกีฬา (Athletes)
          </h1>
          <p className="text-sm text-ink-secondary">
            เข้าถึงข้อมูลโปรไฟล์กลาง 7 แท็บตามสิทธิ์ Privacy Wall ของบทบาทคุณ
          </p>
        </div>
        {canCreate && (
          <button
            type="button"
            onClick={() => setDrawerOpen(true)}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-teal-primary hover:bg-teal-primary/90 text-white text-sm font-medium transition-colors"
          >
            <Plus className="w-4 h-4" />
            เพิ่มนักกีฬา
          </button>
        )}
      </div>

      {/* Filters */}
      <div className="flex items-center gap-3 flex-wrap">
        <select
          value={filterTeam}
          onChange={(e) => setFilterTeam(e.target.value)}
          className="rounded-lg bg-surface border border-border-subtle px-3 py-2 text-xs text-ink-primary"
        >
          <option value="">ทุกทีม</option>
          {teams.map((t) => (
            <option key={t.id} value={t.id}>
              {t.name}
            </option>
          ))}
        </select>
        <select
          value={filterStatus}
          onChange={(e) => setFilterStatus(e.target.value)}
          className="rounded-lg bg-surface border border-border-subtle px-3 py-2 text-xs text-ink-primary"
        >
          <option value="">ทุกสถานะ</option>
          <option value="ACTIVE">ปกติ (ACTIVE)</option>
          <option value="ATTENTION">ต้องติดตาม (ATTENTION)</option>
          <option value="INJURED">บาดเจ็บ (INJURED)</option>
          <option value="INACTIVE">พักใช้งาน (INACTIVE)</option>
        </select>
      </div>

      {/* Athlete Cards */}
      {loading ? (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
          {[1, 2, 3].map((i) => (
            <div key={i} className="h-36 bg-surface rounded-xl animate-pulse" />
          ))}
        </div>
      ) : athletes.length === 0 ? (
        <div className="bg-surface border border-border-subtle rounded-xl p-10 text-center text-sm text-ink-secondary">
          ไม่พบนักกีฬาตามเงื่อนไขที่เลือก
        </div>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
          {athletes.map((ath) => (
            <Link
              key={ath.id}
              href={`/athletes/${ath.id}`}
              className="bg-surface border border-border-subtle hover:border-teal-primary/40 rounded-xl p-5 space-y-3 transition-colors"
            >
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0">
                  <p className="font-semibold text-sm text-ink-primary truncate">
                    {ath.display_name}
                  </p>
                  <p className="text-xs font-mono text-ink-muted">
                    {ath.athlete_code}
                  </p>
                </div>
                <StatusBadge
                  label={careStatusLabel(ath.care_status)}
                  tone={careStatusTone(ath.care_status)}
                />
              </div>
              <div className="text-xs text-ink-secondary space-y-1">
                <p>ทีม: {ath.team_name ?? "-"}</p>
                <p className="tabular-nums">
                  น้ำหนักล่าสุด:{" "}
                  {ath.latest_weight_kg ? `${ath.latest_weight_kg} kg` : "-"}
                </p>
              </div>
              <div className="pt-2 border-t border-border-subtle flex items-center justify-between text-xs">
                <span className="text-ink-muted">{ath.nutrition_display_mode}</span>
                <span className="text-teal-primary font-medium inline-flex items-center gap-1">
                  เปิดโปรไฟล์
                  <ArrowRight className="w-3.5 h-3.5" />
                </span>
              </div>
            </Link>
          ))}
        </div>
      )}

      {/* Slide-over Add Athlete Drawer */}
      {drawerOpen && (
        <div className="fixed inset-0 z-50 bg-navy-primary/40 flex justify-end">
          <div className="w-full max-w-md bg-surface h-full shadow-xl flex flex-col">
            <div className="px-6 py-4 border-b border-border-subtle flex items-center justify-between">
              <h2 className="text-base font-semibold text-ink-primary">
                เพิ่มนักกีฬาใหม่
              </h2>
              <button
                type="button"
                onClick={() => setDrawerOpen(false)}
                className="p-1 rounded-lg hover:bg-canvas text-ink-secondary"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <form
              onSubmit={(e) => void handleCreate(e)}
              className="flex-1 overflow-y-auto p-6 space-y-4"
            >
              {formError && (
                <div className="rounded-lg bg-red-soft border border-red-alert/25 px-3 py-2 text-xs text-red-alert">
                  {formError}
                </div>
              )}

              <div className="space-y-1">
                <label className="text-xs font-medium text-ink-secondary">
                  รหัสนักกีฬา (athlete_code)
                </label>
                <input
                  required
                  value={code}
                  onChange={(e) => setCode(e.target.value)}
                  placeholder="ATH-2026-006"
                  className="w-full rounded-lg border border-border-subtle px-3 py-2 text-sm font-mono"
                />
              </div>

              <div className="space-y-1">
                <label className="text-xs font-medium text-ink-secondary">
                  ทีม
                </label>
                <select
                  value={teamId}
                  onChange={(e) => setTeamId(e.target.value)}
                  className="w-full rounded-lg border border-border-subtle px-3 py-2 text-sm"
                >
                  {teams.map((t) => (
                    <option key={t.id} value={t.id}>
                      {t.name}
                    </option>
                  ))}
                </select>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div className="space-y-1">
                  <label className="text-xs font-medium text-ink-secondary">
                    ตำแหน่ง
                  </label>
                  <input
                    value={position}
                    onChange={(e) => setPosition(e.target.value)}
                    placeholder="Singles / Libero"
                    className="w-full rounded-lg border border-border-subtle px-3 py-2 text-sm"
                  />
                </div>
                <div className="space-y-1">
                  <label className="text-xs font-medium text-ink-secondary">
                    เพศสรีรวิทยา
                  </label>
                  <select
                    value={sex}
                    onChange={(e) => setSex(e.target.value as "MALE" | "FEMALE")}
                    className="w-full rounded-lg border border-border-subtle px-3 py-2 text-sm"
                  >
                    <option value="MALE">MALE</option>
                    <option value="FEMALE">FEMALE</option>
                  </select>
                </div>
              </div>

              <div className="space-y-1">
                <label className="text-xs font-medium text-ink-secondary">
                  วันเกิด (อายุ 18 ปีขึ้นไป)
                </label>
                <input
                  type="date"
                  required
                  value={dob}
                  max={latestAdultBirthDate()}
                  onChange={(e) => setDob(e.target.value)}
                  className="w-full rounded-lg border border-border-subtle px-3 py-2 text-sm"
                />
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div className="space-y-1">
                  <label className="text-xs font-medium text-ink-secondary">
                    น้ำหนัก (kg)
                  </label>
                  <input
                    type="number"
                    step="0.1"
                    required
                    value={weightKg}
                    onChange={(e) => setWeightKg(e.target.value)}
                    className="w-full rounded-lg border border-border-subtle px-3 py-2 text-sm tabular-nums"
                  />
                </div>
                <div className="space-y-1">
                  <label className="text-xs font-medium text-ink-secondary">
                    ส่วนสูง (cm)
                  </label>
                  <input
                    type="number"
                    step="0.1"
                    required
                    value={heightCm}
                    onChange={(e) => setHeightCm(e.target.value)}
                    className="w-full rounded-lg border border-border-subtle px-3 py-2 text-sm tabular-nums"
                  />
                </div>
              </div>

              <div className="pt-4 flex gap-3">
                <button
                  type="button"
                  onClick={() => setDrawerOpen(false)}
                  className="flex-1 rounded-lg border border-border-subtle py-2 text-sm text-ink-secondary hover:bg-canvas"
                >
                  ยกเลิก
                </button>
                <button
                  type="submit"
                  disabled={submitting}
                  className="flex-1 rounded-lg bg-teal-primary text-white py-2 text-sm font-medium hover:bg-teal-primary/90 disabled:opacity-60"
                >
                  {submitting ? "กำลังบันทึก..." : "บันทึกนักกีฬา"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
