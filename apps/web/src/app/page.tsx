"use client";

import { useEffect, useState } from "react";
import {
  Activity,
  Database,
  ShieldCheck,
  Utensils,
  Flame,
  RefreshCw,
} from "lucide-react";

interface HealthResponse {
  status: string;
  service: string;
  version: string;
  environment: string;
  ai_provider: string;
  database: string;
}

const HEALTH_URL = process.env.NEXT_PUBLIC_API_URL
  ? `${process.env.NEXT_PUBLIC_API_URL}/health`
  : "/api/health";

export default function SystemStatusPage() {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  const checkHealth = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetch(HEALTH_URL, {
        cache: "no-store",
      });
      if (!res.ok) {
        throw new Error(`HTTP ${res.status}`);
      }
      const data: HealthResponse = await res.json();
      setHealth(data);
    } catch {
      setHealth(null);
      setError("ไม่สามารถเชื่อมต่อ Backend API ได้ในขณะนี้");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void checkHealth();
  }, []);

  const isHealthy = health?.status === "ok";

  return (
    <main className="min-h-screen bg-canvas flex flex-col">
      {/* Top Bar */}
      <header className="bg-navy-primary text-white border-b border-navy-hover">
        <div className="max-w-5xl mx-auto px-6 h-16 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="w-8 h-8 rounded-lg bg-teal-primary flex items-center justify-center">
              <Activity className="w-5 h-5 text-white" />
            </div>
            <div>
              <span className="font-semibold tracking-tight text-sm">
                SPORTSCIENCE OS
              </span>
              <span className="hidden sm:inline text-xs text-slate-300 ml-2">
                Athlete Intelligence Platform
              </span>
            </div>
          </div>
          <div className="flex items-center gap-3">
            <span className="hidden sm:inline-block text-xs px-2.5 py-1 rounded-full bg-navy-hover text-slate-200 border border-slate-700">
              Sprint 1 · IAM & Dashboard
            </span>
            <a
              href="/login"
              className="text-xs font-medium px-3.5 py-1.5 rounded-lg bg-teal-primary hover:bg-teal-primary/90 text-white transition-colors"
            >
              เข้าสู่ระบบ
            </a>
          </div>
        </div>
      </header>

      {/* Main Content */}
      <section className="flex-1 max-w-5xl w-full mx-auto px-6 py-12 space-y-8">
        <div className="space-y-2">
          <h1 className="text-2xl sm:text-3xl font-semibold text-ink-primary tracking-tight">
            One Athlete. One Data Ecosystem.
          </h1>
          <p className="text-ink-secondary text-sm sm:text-base max-w-2xl">
            ระบบศูนย์กลางวิทยาศาสตร์การกีฬาและโภชนาการกีฬาแบบโมดูลาร์
            พร้อมโครงสร้างฐานข้อมูล Multi-Tenant RLS และฐานข้อมูลอาหารไทย
          </p>
        </div>

        {/* Live Health Card */}
        <div className="bg-surface border border-border-subtle rounded-xl p-6 shadow-sm space-y-5">
          <div className="flex items-center justify-between gap-4 flex-wrap">
            <div className="flex items-center gap-3">
              <div
                className={`w-3 h-3 rounded-full ${
                  loading
                    ? "bg-amber-warning animate-pulse"
                    : isHealthy
                      ? "bg-teal-primary"
                      : "bg-red-alert"
                }`}
              />
              <div>
                <h2 className="font-medium text-ink-primary">
                  สถานะระบบหลังบ้าน (API Health Check)
                </h2>
                <p className="text-xs text-ink-muted tabular-nums">
                  {HEALTH_URL}
                </p>
              </div>
            </div>
            <button
              type="button"
              onClick={() => void checkHealth()}
              disabled={loading}
              className="inline-flex items-center gap-2 px-3.5 py-2 text-xs font-medium rounded-lg border border-border-subtle bg-surface hover:bg-canvas text-ink-primary transition-colors disabled:opacity-60"
            >
              <RefreshCw
                className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`}
              />
              ตรวจสอบอีกครั้ง
            </button>
          </div>

          {error && (
            <div className="rounded-lg border border-red-alert/25 bg-red-soft px-4 py-3 text-sm text-red-alert">
              {error} — กรุณาตรวจสอบว่า FastAPI และ Docker Compose กำลังทำงานอยู่
            </div>
          )}

          {health && (
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 pt-2">
              <div className="rounded-lg bg-canvas p-4 border border-border-subtle">
                <p className="text-xs text-ink-muted">API Status</p>
                <p
                  className={`mt-1 text-sm font-semibold uppercase ${
                    isHealthy ? "text-teal-primary" : "text-amber-warning"
                  }`}
                >
                  {health.status}
                </p>
              </div>
              <div className="rounded-lg bg-canvas p-4 border border-border-subtle">
                <p className="text-xs text-ink-muted">Database</p>
                <p
                  className={`mt-1 text-sm font-semibold ${
                    health.database === "connected"
                      ? "text-teal-primary"
                      : "text-red-alert"
                  }`}
                >
                  {health.database}
                </p>
              </div>
              <div className="rounded-lg bg-canvas p-4 border border-border-subtle">
                <p className="text-xs text-ink-muted">AI Provider</p>
                <p className="mt-1 text-sm font-semibold text-ink-primary uppercase">
                  {health.ai_provider}
                </p>
              </div>
              <div className="rounded-lg bg-canvas p-4 border border-border-subtle">
                <p className="text-xs text-ink-muted">Version</p>
                <p className="mt-1 text-sm font-semibold text-ink-primary tabular-nums">
                  v{health.version}
                </p>
              </div>
            </div>
          )}
        </div>

        {/* Architecture Pillars */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          <div className="bg-surface border border-border-subtle rounded-xl p-5 space-y-2">
            <div className="w-9 h-9 rounded-lg bg-teal-soft text-teal-primary flex items-center justify-center">
              <Database className="w-5 h-5" />
            </div>
            <h3 className="font-medium text-sm text-ink-primary">
              PostgreSQL 16 + RLS
            </h3>
            <p className="text-xs text-ink-secondary leading-relaxed">
              ครบ 21 ตารางรองรับทั้ง 7 โมดูล พร้อม Force RLS แยกข้อมูลองค์กร
            </p>
          </div>
          <div className="bg-surface border border-border-subtle rounded-xl p-5 space-y-2">
            <div className="w-9 h-9 rounded-lg bg-teal-soft text-teal-primary flex items-center justify-center">
              <Utensils className="w-5 h-5" />
            </div>
            <h3 className="font-medium text-sm text-ink-primary">
              ฐานข้อมูลอาหารไทย
            </h3>
            <p className="text-xs text-ink-secondary leading-relaxed">
              Seed อาหารไทยและอาหารเสริม WADA พร้อมหน่วยวัดทัพพี/จาน/ชาม
            </p>
          </div>
          <div className="bg-surface border border-border-subtle rounded-xl p-5 space-y-2">
            <div className="w-9 h-9 rounded-lg bg-amber-soft text-amber-warning flex items-center justify-center">
              <Flame className="w-5 h-5" />
            </div>
            <h3 className="font-medium text-sm text-ink-primary">
              Fueling Flame Engine
            </h3>
            <p className="text-xs text-ink-secondary leading-relaxed">
              ระบบรักษาความสม่ำเสมอที่ปลอดภัยทางคลินิก (เขตเวลา Asia/Bangkok)
            </p>
          </div>
          <div className="bg-surface border border-border-subtle rounded-xl p-5 space-y-2">
            <div className="w-9 h-9 rounded-lg bg-canvas text-navy-primary flex items-center justify-center">
              <ShieldCheck className="w-5 h-5" />
            </div>
            <h3 className="font-medium text-sm text-ink-primary">
              PDPA Privacy Wall
            </h3>
            <p className="text-xs text-ink-secondary leading-relaxed">
              ควบคุมสิทธิ์ 5 Roles พร้อม Consent รายบุคคลและ Audit Logs
            </p>
          </div>
        </div>
      </section>

      <footer className="max-w-5xl w-full mx-auto px-6 py-6 text-xs text-ink-muted">
        Synthetic Demo Data Only · Kasem Sports Science Center (Demo) ·
        SPORTSCIENCE OS
      </footer>
    </main>
  );
}
