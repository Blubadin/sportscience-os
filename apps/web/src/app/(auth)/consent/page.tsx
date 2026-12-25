"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { ShieldCheck, CheckCircle2, ArrowLeft } from "lucide-react";
import { apiFetch, ApiError } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-store";

interface AthleteListItem {
  id: string;
  athlete_code: string;
  display_name: string;
}

interface ConsentRecord {
  id: string;
  consent_version: string;
  share_nutrition_summary_with_coach: boolean;
  allow_ai_food_processing: boolean;
  consented_at: string;
  revoked_at: string | null;
}

// v1.1 is the first text that names the external AI recipient (see core/consent.py).
const CONSENT_VERSION = "PDPA-v1.1";

export default function PdpaConsentPage() {
  const { user, loading: authLoading } = useAuth();
  const [athlete, setAthlete] = useState<AthleteListItem | null>(null);
  const [history, setHistory] = useState<ConsentRecord[]>([]);
  const [shareWithCoach, setShareWithCoach] = useState(false);
  const [allowAi, setAllowAi] = useState(false);
  const [needsAiRenewal, setNeedsAiRenewal] = useState(false);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (authLoading || !user) return;
    void (async () => {
      try {
        const list = await apiFetch<AthleteListItem[]>("/api/v1/athletes");
        if (list.length > 0) {
          const target = list[0];
          setAthlete(target);
          const consents = await apiFetch<ConsentRecord[]>(
            `/api/v1/athletes/${target.id}/consents`
          );
          setHistory(consents);
          const active = consents.find((c) => c.revoked_at === null);
          if (active) {
            setShareWithCoach(active.share_nutrition_summary_with_coach);
            // An older consent never covered sending data out, so it must be given again.
            const isCurrent = active.consent_version === CONSENT_VERSION;
            setAllowAi(isCurrent && active.allow_ai_food_processing);
            setNeedsAiRenewal(!isCurrent && active.allow_ai_food_processing);
          }
        }
      } catch (err) {
        setError(err instanceof ApiError ? err.message : "โหลดข้อมูลไม่สำเร็จ");
      }
    })();
  }, [authLoading, user]);

  const handleSave = async () => {
    if (!athlete) return;
    setSaving(true);
    setMessage(null);
    setError(null);
    try {
      const updated = await apiFetch<ConsentRecord>(
        `/api/v1/athletes/${athlete.id}/consents`,
        {
          method: "POST",
          body: JSON.stringify({
            consent_version: CONSENT_VERSION,
            share_nutrition_summary_with_coach: shareWithCoach,
            allow_ai_food_processing: allowAi,
            reason: "Updated from Thai PDPA consent screen",
          }),
        }
      );
      setHistory((prev) => [
        updated,
        ...prev.map((c) =>
          c.revoked_at === null
            ? { ...c, revoked_at: new Date().toISOString() }
            : c
        ),
      ]);
      setNeedsAiRenewal(false);
      setMessage("บันทึกความยินยอมตาม PDPA มาตรา 26 เรียบร้อยแล้ว");
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "ไม่สามารถบันทึกความยินยอมได้ (ต้องเป็นบัญชีนักกีฬาเจ้าของข้อมูลหรือผู้ดูแลระบบ)"
      );
    } finally {
      setSaving(false);
    }
  };

  return (
    <main className="min-h-screen bg-canvas py-10 px-4">
      <div className="max-w-2xl mx-auto space-y-6">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-teal-soft text-teal-primary flex items-center justify-center">
              <ShieldCheck className="w-5 h-5" />
            </div>
            <div>
              <h1 className="text-lg font-semibold text-ink-primary">
                ความยินยอมข้อมูลสุขภาพ (PDPA มาตรา 26)
              </h1>
              <p className="text-xs text-ink-secondary">
                {athlete
                  ? `${athlete.display_name} · ${athlete.athlete_code}`
                  : "จัดการสิทธิ์การเข้าถึงข้อมูลโภชนาการส่วนบุคคล"}
              </p>
            </div>
          </div>
          <Link
            href={user?.role === "ATHLETE" ? "/" : "/overview"}
            className="inline-flex items-center gap-1.5 text-xs text-ink-secondary hover:text-ink-primary"
          >
            <ArrowLeft className="w-3.5 h-3.5" />
            กลับ
          </Link>
        </div>

        <div className="bg-surface border border-border-subtle rounded-xl p-6 space-y-5 shadow-sm">
          <p className="text-sm text-ink-secondary leading-relaxed">
            ข้อมูลอาหาร ผลวิเคราะห์สารอาหาร และสัดส่วนร่างกายถือเป็นข้อมูลส่วนบุคคลอ่อนไหวตามพระราชบัญญัติคุ้มครองข้อมูลส่วนบุคคล (PDPA มาตรา 26) คุณสามารถปรับเปลี่ยนหรือเพิกถอนความยินยอมได้ตลอดเวลา
          </p>

          {message && (
            <div className="flex items-center gap-2 rounded-lg bg-teal-soft border border-teal-primary/25 px-4 py-3 text-sm text-teal-primary">
              <CheckCircle2 className="w-4 h-4 shrink-0" />
              <span>{message}</span>
            </div>
          )}
          {error && (
            <div className="rounded-lg bg-red-soft border border-red-alert/25 px-4 py-3 text-sm text-red-alert">
              {error}
            </div>
          )}

          <label className="flex items-start gap-3 p-4 rounded-xl border border-border-subtle bg-canvas/50 cursor-pointer">
            <input
              type="checkbox"
              checked={shareWithCoach}
              onChange={(e) => setShareWithCoach(e.target.checked)}
              className="mt-1 h-4 w-4 rounded accent-teal-primary"
            />
            <div className="space-y-1">
              <p className="text-sm font-medium text-ink-primary">
                อนุญาตให้โค้ชสมรรถภาพ (S&C Coach) เห็นสรุปความพร้อมด้านโภชนาการ
              </p>
              <p className="text-xs text-ink-secondary">
                โค้ชจะเห็นเฉพาะสถานะภาพรวมเท่านั้น{" "}
                <strong>จะไม่เห็นภาพถ่ายอาหารหรือรายละเอียดรายมื้อ</strong>{" "}
                (ปิดไว้เป็นค่าเริ่มต้น)
              </p>
            </div>
          </label>

          <label className="flex items-start gap-3 p-4 rounded-xl border border-border-subtle bg-canvas/50 cursor-pointer">
            <input
              type="checkbox"
              checked={allowAi}
              onChange={(e) => setAllowAi(e.target.checked)}
              className="mt-1 h-4 w-4 rounded accent-teal-primary"
            />
            <div className="space-y-1">
              <p className="text-sm font-medium text-ink-primary">
                อนุญาตให้ส่งข้อมูลมื้ออาหารให้ AI ภายนอก (Google Gemini) ช่วยวิเคราะห์
              </p>
              {needsAiRenewal && (
                <p className="text-xs font-medium text-ink-primary bg-amber-soft border border-amber-warning/30 rounded-lg px-2.5 py-1.5">
                  ข้อความยินยอมมีการเปลี่ยนแปลง กรุณาอ่านและเลือกใหม่
                  ระหว่างนี้ระบบจะไม่ส่งข้อมูลให้ AI
                </p>
              )}
              <ul className="text-xs text-ink-secondary list-disc pl-4 space-y-0.5">
                <li>
                  <strong>ผู้รับข้อมูล:</strong> Google (Gemini API)
                  ซึ่งอาจประมวลผลในต่างประเทศ และเก็บข้อมูลไว้ช่วงหนึ่งตามเงื่อนไขของ Google
                </li>
                <li>
                  <strong>ข้อมูลที่ส่ง:</strong> รูปอาหาร (ลบพิกัด GPS และข้อมูลเครื่องแล้ว)
                  ช่วงมื้อ และข้อความที่คุณพิมพ์ ระบบไม่ส่งชื่อหรือรหัสนักกีฬา
                  จึงไม่ควรพิมพ์ข้อมูลส่วนตัวหรือถ่ายติดใบหน้าบุคคล
                </li>
                <li>
                  <strong>วัตถุประสงค์:</strong>{" "}
                  ช่วยระบุชนิดและปริมาณอาหารเท่านั้น โดยนักโภชนาการเป็นผู้ตรวจสอบก่อนนำไปใช้
                </li>
                <li>
                  ไม่อนุญาตก็ยังบันทึกอาหารเองได้ตามปกติ และถอนความยินยอมได้ทุกเมื่อ
                  โดยจะหยุดส่งข้อมูลครั้งต่อไปทันที
                </li>
              </ul>
            </div>
          </label>

          <button
            type="button"
            disabled={saving || !athlete}
            onClick={() => void handleSave()}
            className="w-full sm:w-auto px-6 py-2.5 rounded-lg bg-teal-primary hover:bg-teal-primary/90 text-white text-sm font-medium transition-colors disabled:opacity-60"
          >
            {saving ? "กำลังบันทึก..." : "บันทึกการตั้งค่า PDPA"}
          </button>
        </div>

        {history.length > 0 && (
          <div className="bg-surface border border-border-subtle rounded-xl p-5 space-y-3">
            <h2 className="text-sm font-semibold text-ink-primary">
              ประวัติความยินยอม (Versioned Consent History)
            </h2>
            <div className="divide-y divide-border-subtle">
              {history.map((c) => (
                <div
                  key={c.id}
                  className="py-2.5 flex items-center justify-between gap-4 text-xs"
                >
                  <div>
                    <span className="font-medium text-ink-primary">
                      {c.consent_version}
                    </span>
                    <span className="text-ink-muted ml-2 tabular-nums">
                      {new Date(c.consented_at).toLocaleString("th-TH")}
                    </span>
                    <p className="text-ink-secondary mt-0.5">
                      แชร์สรุปให้โค้ช:{" "}
                      {c.share_nutrition_summary_with_coach ? "อนุญาต" : "ไม่อนุญาต"}{" "}
                      · วิเคราะห์ด้วย AI:{" "}
                      {c.allow_ai_food_processing ? "อนุญาต" : "ไม่อนุญาต"}
                    </p>
                  </div>
                  <span
                    className={`px-2 py-0.5 rounded-full text-[11px] font-medium ${
                      c.revoked_at === null
                        ? "bg-teal-soft text-teal-primary"
                        : "bg-canvas text-ink-muted"
                    }`}
                  >
                    {c.revoked_at === null ? "ใช้งานอยู่" : "แทนที่แล้ว"}
                  </span>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </main>
  );
}
