"use client";

import { useEffect } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Bell,
  CalendarClock,
  LayoutDashboard,
  LayoutGrid,
  ListChecks,
  LogOut,
  RefreshCw,
  Settings,
  Users,
  Workflow,
} from "lucide-react";

import { Avatar, Badge, Button, cn } from "@/components/ui";
import { ROLE_LABELS } from "@/lib/constants";
import { useAuth } from "@/lib/auth";

const NAV_ITEMS = [
  { href: "/workbench", label: "工作台", icon: LayoutDashboard, roles: "all" },
  { href: "/customers", label: "客户", icon: Users, roles: "business" },
  { href: "/visits", label: "拜访", icon: CalendarClock, roles: "business" },
  { href: "/opportunities", label: "商机", icon: LayoutGrid, roles: "business" },
  { href: "/tasks", label: "任务", icon: ListChecks, roles: "business" },
  { href: "/notifications", label: "通知", icon: Bell, roles: "business" },
  { href: "/admin", label: "管理后台", icon: Settings, roles: "admin" },
  { href: "/outbox", label: "投递队列", icon: RefreshCw, roles: "admin" },
];

function isActive(pathname: string, href: string) {
  return pathname === href || pathname.startsWith(`${href}/`);
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const { user, logout } = useAuth();
  const pathname = usePathname();
  const router = useRouter();
  const isHr = user?.role_code === "hr_ops";

  useEffect(() => {
    if (isHr && pathname !== "/workbench") {
      router.replace("/workbench");
    }
  }, [isHr, pathname, router]);

  if (!user) return null;

  const items = NAV_ITEMS.filter((item) => {
    if (item.roles === "all") return true;
    if (item.roles === "admin") return user.role_code === "admin";
    return !isHr;
  });

  return (
    <div className="min-h-screen bg-slate-50">
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-64 flex-col border-r border-slate-200 bg-white lg:flex">
        <div className="flex h-16 items-center gap-2 border-b border-slate-100 px-5">
          <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-indigo-600 text-white shadow-sm">
            <Workflow className="h-5 w-5" />
          </span>
          <div>
            <p className="text-sm font-semibold tracking-tight">BizFlow AI</p>
            <p className="text-[10px] text-slate-400">商务协同工作台</p>
          </div>
        </div>

        <nav className="flex-1 space-y-1 px-3 py-4">
          {items.map((item) => {
            const Icon = item.icon;
            const active = isActive(pathname, item.href);
            return (
              <Link
                key={item.href}
                href={item.href}
                className={cn(
                  "flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium transition",
                  active
                    ? "bg-indigo-50 text-indigo-700"
                    : "text-slate-600 hover:bg-slate-100 hover:text-slate-900",
                )}
              >
                <Icon className={cn("h-4 w-4", active ? "text-indigo-600" : "text-slate-400")} />
                {item.label}
              </Link>
            );
          })}
        </nav>

        <div className="border-t border-slate-100 p-3">
          <div className="rounded-xl bg-slate-50 p-3">
            <div className="flex items-center gap-3">
              <Avatar name={user.name} />
              <div className="min-w-0">
                <p className="truncate text-xs font-medium text-slate-800">
                  {user.name}
                </p>
                <p className="mt-0.5 truncate text-[10px] text-slate-500">
                  {ROLE_LABELS[user.role_code] ?? user.role_code}
                </p>
              </div>
            </div>
            <Button
              variant="ghost"
              size="sm"
              className="mt-2 w-full justify-start text-slate-500"
              onClick={() => void logout()}
            >
              <LogOut className="h-3.5 w-3.5" />
              退出登录
            </Button>
          </div>
        </div>
      </aside>

      <div className="lg:pl-64">
        <header className="sticky top-0 z-20 border-b border-slate-200 bg-white/85 backdrop-blur lg:hidden">
          <div className="flex h-14 items-center justify-between px-4">
            <div className="flex items-center gap-2">
              <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-indigo-600 text-white">
                <Workflow className="h-4 w-4" />
              </span>
              <span className="text-sm font-semibold">BizFlow AI</span>
            </div>
            <div className="flex items-center gap-2">
              <Badge tone="indigo">
                {ROLE_LABELS[user.role_code] ?? user.role_code}
              </Badge>
              <Avatar name={user.name} className="h-7 w-7 text-[10px]" />
              <button
                type="button"
                onClick={() => void logout()}
                className="rounded-lg p-1.5 text-slate-400 transition hover:bg-slate-100 hover:text-slate-700"
                aria-label="退出登录"
              >
                <LogOut className="h-4 w-4" />
              </button>
            </div>
          </div>
          <nav className="flex gap-1 overflow-x-auto px-3 pb-2">
            {items.map((item) => {
              const Icon = item.icon;
              const active = isActive(pathname, item.href);
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={cn(
                    "flex shrink-0 items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium",
                    active
                      ? "bg-indigo-50 text-indigo-700"
                      : "text-slate-500 hover:bg-slate-100",
                  )}
                >
                  <Icon className="h-3.5 w-3.5" />
                  {item.label}
                </Link>
              );
            })}
          </nav>
        </header>

        <main className="mx-auto w-full max-w-7xl px-4 py-6 sm:px-6 lg:px-8 lg:py-8">
          {children}
        </main>
      </div>
    </div>
  );
}
