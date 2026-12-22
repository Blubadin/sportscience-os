"use client";

import { useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { Activity, ShieldCheck } from "lucide-react";
import { useAuth } from "@/lib/auth-store";
import { ApiError } from "@/lib/api-client";

const DEMO_ACCOUNTS = [
  { label: "นักโภชนาการกีฬา (Dietitian)", email: "dietitian@kasem-demo.local" },
  { label: "ผู้ดูแลระบบ (Org Admin)", email: "admin@kasem-demo.local" },
  { label: "โค้ชสมรรถภาพ (S&C Coach)", email: "coach@kasem-demo.local" },
  { label: "นักวิทยาศาสตร์การกีฬา (Staff)", email: "staff@kasem-demo.local" },
  { label: "นักกีฬา (Athlete)", email: "athlete1@kasem-demo.local" },
];

export default function LoginPage() {
  const router = useRouter();
  const { login } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      const user = await login(email, password);
      if (user.role === "ATHLETE") {
        router.push("/consent");
      } else if (user.role === "SC_COACH") {
        router.push("/athletes");
      } else {
        router.push("/overview");
      }
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "ไม่สามารถเข้าสู่ระบบได้ กรุณาลองใหม่อีกครั้ง"
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <main className="min-h-screen bg-canvas flex flex-col justify-center items-center px-4 py-12">
      <div className="w-full max-w-md space-y-6">
        <div className="flex flex-col items-center text-center space-y-2">
          <div className="w-11 h-11 rounded-xl bg-navy-primary text-teal-primary flex items-center justify-center shadow-sm">
            <Activity className="w-6 h-6" />
          </div>
          <h1 className="text-xl font-semibold text-ink-primary tracking-tight">
            SPORTSCIENCE OS
          </h1>
          <p className="text-sm text-ink-secondary">
            เข้าสู่ระบบเพื่อใช้งานแพลตฟอร์มวิทยาศาสตร์การกีฬา
          </p>
        </div>

        <form
          onSubmit={(e) => void handleSubmit(e)}
          className="bg-surface border border-border-subtle rounded-xl p-6 shadow-sm space-y-4"
        >
          {error && (
            <div className="rounded-lg bg-red-soft border border-red-alert/25 px-3.5 py-2.5 text-sm text-red-alert">
              {error}
            </div>
          )}

          <div className="space-y-1.5">
            <label
              htmlFor="email"
              className="block text-xs font-medium text-ink-secondary"
            >
              อีเมล (Email)
            </label>
            <input
              id="email"
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="name@kasem-demo.local"
              className="w-full rounded-lg border border-border-subtle px-3.5 py-2 text-sm text-ink-primary focus:outline-none focus:ring-2 focus:ring-teal-primary/30 focus:border-teal-primary"
            />
          </div>

          <div className="space-y-1.5">
            <label
              htmlFor="password"
              className="block text-xs font-medium text-ink-secondary"
            >
              รหัสผ่าน (Password)
            </label>
            <input
              id="password"
              type="password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="••••••••"
              className="w-full rounded-lg border border-border-subtle px-3.5 py-2 text-sm text-ink-primary focus:outline-none focus:ring-2 focus:ring-teal-primary/30 focus:border-teal-primary"
            />
          </div>

          <button
            type="submit"
            disabled={submitting}
            className="w-full rounded-lg bg-teal-primary hover:bg-teal-primary/90 text-white font-medium text-sm py-2.5 transition-colors disabled:opacity-60"
          >
            {submitting ? "กำลังตรวจสอบสิทธิ์..." : "เข้าสู่ระบบ"}
          </button>

          <div className="pt-3 border-t border-border-subtle space-y-2">
            <div className="flex items-center gap-1.5 text-xs text-ink-muted">
              <ShieldCheck className="w-3.5 h-3.5 text-teal-primary" />
              <span>บัญชีจำลองสำหรับทดสอบ (Synthetic Demo Accounts)</span>
            </div>
            <div className="grid grid-cols-1 gap-1.5">
              {DEMO_ACCOUNTS.map((acct) => (
                <button
                  key={acct.email}
                  type="button"
                  onClick={() => {
                    setEmail(acct.email);
                    setPassword("DemoPass!2026");
                  }}
                  className="text-left text-xs px-3 py-1.5 rounded-lg bg-canvas hover:bg-teal-soft/60 border border-border-subtle text-ink-secondary flex items-center justify-between transition-colors"
                >
                  <span className="font-medium text-ink-primary">
                    {acct.label}
                  </span>
                  <span className="text-ink-muted font-mono text-[11px]">
                    {acct.email}
                  </span>
                </button>
              ))}
            </div>
          </div>
        </form>

        <p className="text-center text-xs text-ink-muted">
          <Link href="/" className="hover:text-ink-primary underline">
            กลับหน้าตรวจสอบสถานะระบบ
          </Link>
        </p>
      </div>
    </main>
  );
}
