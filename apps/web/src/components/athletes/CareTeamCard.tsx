"use client";

import { useEffect, useState } from "react";
import { UserPlus, Users, X } from "lucide-react";
import { apiFetch, ApiError } from "@/lib/api-client";
import { StatusBadge } from "@/components/ui/StatusBadge";

interface StaffUser {
  id: string;
  full_name: string;
  email: string;
  role: string;
}

interface CareTeamMember {
  staff_user_id: string;
  full_name: string;
  email: string;
  role: string;
  is_active: boolean;
  is_primary_dietitian: boolean;
  can_view_nutrition_summary: boolean;
}

const ROLE_LABEL: Record<string, string> = {
  SPORTS_DIETITIAN: "นักโภชนาการ",
  SC_COACH: "โค้ช",
  SPORTS_SCIENCE_STAFF: "นักวิทยาศาสตร์การกีฬา",
};

/** ORG_ADMIN only: the API rejects every other role. */
export function CareTeamCard({ athleteId }: { athleteId: string }) {
  const [team, setTeam] = useState<CareTeamMember[] | null>(null);
  const [staff, setStaff] = useState<StaffUser[]>([]);
  const [selected, setSelected] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const base = `/api/v1/athletes/${athleteId}/care-team`;

  const run = async (action: () => Promise<void>) => {
    setBusy(true);
    setError(null);
    try {
      await action();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "เชื่อมต่อระบบไม่สำเร็จ");
    } finally {
      setBusy(false);
    }
  };

  useEffect(() => {
    void run(async () => {
      const [members, users] = await Promise.all([
        apiFetch<CareTeamMember[]>(base),
        apiFetch<StaffUser[]>("/api/v1/athletes/care-team/assignable-staff"),
      ]);
      setTeam(members);
      setStaff(users);
    });
  }, [base]);

  const save = (
    userId: string,
    body: { is_primary_dietitian: boolean; can_view_nutrition_summary: boolean }
  ) =>
    run(async () => {
      setTeam(
        await apiFetch<CareTeamMember[]>(`${base}/${userId}`, {
          method: "PUT",
          body: JSON.stringify(body),
        })
      );
      setSelected("");
    });

  const remove = (member: CareTeamMember) => {
    if (
      !window.confirm(
        `ถอน ${member.full_name} ออกจากทีมดูแล? ผู้ใช้จะเข้าถึงข้อมูลนักกีฬาคนนี้ไม่ได้ทันที`
      )
    )
      return;
    void run(async () => {
      setTeam(
        await apiFetch<CareTeamMember[]>(`${base}/${member.staff_user_id}`, {
          method: "DELETE",
        })
      );
    });
  };

  const available = staff.filter(
    (s) => !team?.some((m) => m.staff_user_id === s.id)
  );

  return (
    <section className="bg-surface border border-border-subtle rounded-xl p-5 space-y-4">
      <div>
        <h3 className="text-sm font-semibold text-ink-primary flex items-center gap-2">
          <Users className="w-4 h-4 text-teal-primary" />
          ทีมดูแลนักกีฬา
        </h3>
        <p className="text-xs text-ink-muted">
          เฉพาะผู้ที่อยู่ในรายการนี้เท่านั้นที่เข้าถึงข้อมูลนักกีฬาคนนี้ได้
        </p>
      </div>

      {error && (
        <div
          role="alert"
          className="rounded-lg bg-red-soft border border-red-alert/25 px-4 py-2.5 text-xs text-red-alert"
        >
          {error}
        </div>
      )}

      {team && (
        <>
          <ul className="divide-y divide-border-subtle border-y border-border-subtle">
            {team.length === 0 && (
              <li className="py-3 text-xs text-ink-muted">
                ยังไม่มีผู้ดูแล จึงยังไม่มีโค้ชหรือเจ้าหน้าที่คนใดเห็นนักกีฬาคนนี้
              </li>
            )}
            {team.map((m) => (
              <li
                key={m.staff_user_id}
                className="py-3 flex items-center justify-between gap-3 flex-wrap text-xs"
              >
                <div className="min-w-0">
                  <p className="font-medium text-ink-primary">
                    {m.full_name}
                    {!m.is_active && (
                      <span className="text-ink-muted"> (ปิดบัญชีแล้ว)</span>
                    )}
                  </p>
                  <p className="text-ink-muted break-all">
                    {ROLE_LABEL[m.role] ?? m.role} · {m.email}
                  </p>
                </div>
                <div className="flex items-center gap-3">
                  {m.role === "SPORTS_DIETITIAN" ? (
                    m.is_primary_dietitian ? (
                      <StatusBadge label="นักโภชนาการหลัก" tone="teal" />
                    ) : (
                      m.is_active && (
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() =>
                            void save(m.staff_user_id, {
                              is_primary_dietitian: true,
                              can_view_nutrition_summary: true,
                            })
                          }
                          className="px-3 py-1.5 rounded-lg border border-border-subtle text-ink-secondary hover:bg-canvas disabled:opacity-50"
                        >
                          ตั้งเป็นนักโภชนาการหลัก
                        </button>
                      )
                    )
                  ) : (
                    <label className="inline-flex items-center gap-2 text-ink-secondary">
                      <input
                        type="checkbox"
                        disabled={busy || !m.is_active}
                        checked={m.can_view_nutrition_summary}
                        onChange={(e) =>
                          void save(m.staff_user_id, {
                            is_primary_dietitian: false,
                            can_view_nutrition_summary: e.target.checked,
                          })
                        }
                      />
                      ดูสรุปโภชนาการ
                      {m.role === "SC_COACH" && " (ต้องมี consent ด้วย)"}
                    </label>
                  )}
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => remove(m)}
                    aria-label={`ถอน ${m.full_name} ออกจากทีมดูแล`}
                    className="text-red-alert hover:bg-red-soft p-1.5 rounded-lg disabled:opacity-50"
                  >
                    <X className="w-4 h-4" />
                  </button>
                </div>
              </li>
            ))}
          </ul>

          <div className="flex gap-2 flex-wrap">
            <select
              aria-label="เลือกผู้ดูแลที่จะเพิ่ม"
              value={selected}
              disabled={busy || available.length === 0}
              onChange={(e) => setSelected(e.target.value)}
              className="flex-1 min-w-[220px] rounded-lg border border-border-subtle bg-surface px-3 py-2 text-xs"
            >
              <option value="">
                {available.length === 0 ? "เพิ่มครบทุกคนแล้ว" : "เลือกผู้ดูแล..."}
              </option>
              {available.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.full_name} · {ROLE_LABEL[s.role] ?? s.role}
                </option>
              ))}
            </select>
            <button
              type="button"
              disabled={busy || !selected}
              onClick={() =>
                void save(selected, {
                  is_primary_dietitian: false,
                  can_view_nutrition_summary: true,
                })
              }
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-teal-primary text-white text-xs font-medium disabled:opacity-50"
            >
              <UserPlus className="w-4 h-4" />
              เพิ่มผู้ดูแล
            </button>
          </div>
        </>
      )}
    </section>
  );
}
