"use client";

import { useEffect, type ReactNode } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Activity,
  BarChart3,
  Bell,
  Dumbbell,
  FileText,
  HeartPulse,
  LayoutDashboard,
  LogOut,
  MessageSquare,
  Search,
  Settings,
  Users,
  Utensils,
} from "lucide-react";
import { useAuth } from "@/lib/auth-store";

interface NavItem {
  key: string;
  label: string;
  href: string;
  icon: typeof LayoutDashboard;
  roles: string[];
  badge?: string;
}

// Exact 9 menu items per blueprint spec, filtered by role
const NAV_ITEMS: NavItem[] = [
  {
    key: "overview",
    label: "Overview",
    href: "/overview",
    icon: LayoutDashboard,
    roles: ["ORG_ADMIN", "SPORTS_DIETITIAN", "SPORTS_SCIENCE_STAFF"],
  },
  {
    key: "athletes",
    label: "Athletes",
    href: "/athletes",
    icon: Users,
    roles: ["ORG_ADMIN", "SPORTS_DIETITIAN", "SC_COACH", "SPORTS_SCIENCE_STAFF"],
  },
  {
    key: "nutrition",
    label: "Nutrition",
    href: "/athletes",
    icon: Utensils,
    roles: ["SPORTS_DIETITIAN", "SPORTS_SCIENCE_STAFF"],
    badge: "S2",
  },
  {
    key: "training",
    label: "Training",
    href: "/athletes",
    icon: Dumbbell,
    roles: ["ORG_ADMIN", "SPORTS_DIETITIAN", "SC_COACH", "SPORTS_SCIENCE_STAFF"],
    badge: "S4",
  },
  {
    key: "performance",
    label: "Performance",
    href: "/athletes",
    icon: BarChart3,
    roles: ["ORG_ADMIN", "SPORTS_DIETITIAN", "SC_COACH", "SPORTS_SCIENCE_STAFF"],
    badge: "S4",
  },
  {
    key: "recovery",
    label: "Recovery",
    href: "/athletes",
    icon: HeartPulse,
    roles: ["ORG_ADMIN", "SPORTS_DIETITIAN", "SC_COACH", "SPORTS_SCIENCE_STAFF"],
    badge: "S4",
  },
  {
    key: "messages",
    label: "Messages",
    href: "/athletes",
    icon: MessageSquare,
    roles: ["SPORTS_DIETITIAN", "SC_COACH", "SPORTS_SCIENCE_STAFF"],
    badge: "S2",
  },
  {
    key: "reports",
    label: "Reports",
    href: "/overview",
    icon: FileText,
    roles: ["ORG_ADMIN", "SPORTS_DIETITIAN", "SPORTS_SCIENCE_STAFF"],
    badge: "S3",
  },
  {
    key: "settings",
    label: "Settings",
    href: "/consent",
    icon: Settings,
    roles: ["ORG_ADMIN", "SPORTS_DIETITIAN", "SC_COACH", "SPORTS_SCIENCE_STAFF"],
  },
];

export default function DashboardLayout({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const { user, loading, logout } = useAuth();

  useEffect(() => {
    if (!loading && !user) {
      router.replace("/login");
    }
  }, [loading, user, router]);

  if (loading || !user) {
    return (
      <div className="min-h-screen bg-canvas flex items-center justify-center text-sm text-ink-secondary">
        กำลังตรวจสอบสิทธิ์การใช้งาน...
      </div>
    );
  }

  const visibleNav = NAV_ITEMS.filter((item) => item.roles.includes(user.role));

  return (
    <div className="min-h-screen flex bg-canvas">
      {/* Left Sidebar — Navy #101C2B */}
      <aside className="w-60 shrink-0 bg-navy-primary text-slate-200 flex flex-col border-r border-navy-hover">
        <div className="h-16 px-5 flex items-center gap-3 border-b border-navy-hover">
          <div className="w-8 h-8 rounded-lg bg-teal-primary text-white flex items-center justify-center shrink-0">
            <Activity className="w-4 h-4" />
          </div>
          <div className="min-w-0">
            <p className="text-sm font-semibold text-white tracking-tight truncate">
              SPORTSCIENCE OS
            </p>
            <p className="text-[11px] text-slate-400 truncate">
              Kasem Sports Demo
            </p>
          </div>
        </div>

        <nav className="flex-1 px-3 py-4 space-y-1 overflow-y-auto">
          {visibleNav.map((item) => {
            const Icon = item.icon;
            const active =
              !item.badge &&
              (pathname === item.href ||
                (item.href !== "/overview" && pathname.startsWith(item.href)));
            return (
              <Link
                key={item.key}
                href={item.href}
                className={`flex items-center justify-between gap-2 px-3 py-2 rounded-lg text-sm transition-colors ${
                  active
                    ? "bg-teal-primary text-white font-medium"
                    : "text-slate-300 hover:bg-navy-hover hover:text-white"
                }`}
              >
                <span className="flex items-center gap-2.5 truncate">
                  <Icon className="w-4 h-4 shrink-0" />
                  <span className="truncate">{item.label}</span>
                </span>
                {item.badge && (
                  <span className="text-[10px] px-1.5 py-0.5 rounded bg-navy-hover text-slate-400 border border-slate-700">
                    {item.badge}
                  </span>
                )}
              </Link>
            );
          })}
        </nav>

        <div className="p-3 border-t border-navy-hover">
          <button
            type="button"
            onClick={logout}
            className="w-full flex items-center gap-2.5 px-3 py-2 rounded-lg text-sm text-slate-300 hover:bg-navy-hover hover:text-white transition-colors"
          >
            <LogOut className="w-4 h-4" />
            <span>ออกจากระบบ</span>
          </button>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex-1 min-w-0 flex flex-col">
        <header className="h-16 bg-surface border-b border-border-subtle px-6 flex items-center justify-between gap-4 shrink-0">
          <div className="relative w-full max-w-sm">
            <Search className="w-4 h-4 text-ink-muted absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="search"
              placeholder="ค้นหานักกีฬาหรือรหัส ATH..."
              className="w-full pl-9 pr-3 py-1.5 rounded-lg bg-canvas border border-border-subtle text-sm text-ink-primary focus:outline-none focus:ring-2 focus:ring-teal-primary/25"
            />
          </div>

          <div className="flex items-center gap-3 shrink-0">
            <button
              type="button"
              aria-label="Notifications"
              className="w-9 h-9 rounded-lg border border-border-subtle hover:bg-canvas flex items-center justify-center text-ink-secondary"
            >
              <Bell className="w-4 h-4" />
            </button>
            <div className="text-right hidden sm:block">
              <p className="text-xs font-medium text-ink-primary leading-tight">
                {user.full_name}
              </p>
              <p className="text-[11px] text-ink-muted leading-tight">
                {user.role}
              </p>
            </div>
          </div>
        </header>

        <main className="flex-1 p-6 max-w-7xl w-full mx-auto">{children}</main>
      </div>
    </div>
  );
}
