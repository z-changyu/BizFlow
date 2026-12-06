"use client";

import { useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { ArrowRight, BarChart3, ShieldCheck, Sparkles, Workflow } from "lucide-react";

import { Alert, Button, Field, Input } from "@/components/ui";
import { ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";

const DEMO_ACCOUNTS = [
  {
    label: "商务人员",
    email: "sales@bizflow.dev",
    password: "Sales123!",
    hint: "只看本人负责的数据",
  },
  {
    label: "商务负责人",
    email: "manager@bizflow.dev",
    password: "Manager123!",
    hint: "本团队及所有下级团队",
  },
  {
    label: "HR / 商务运营",
    email: "hr@bizflow.dev",
    password: "Hr123!",
    hint: "仅白名单聚合指标",
  },
];

const PIPELINE = [
  { label: "初步接触", color: "bg-slate-400" },
  { label: "需求确认", color: "bg-sky-400" },
  { label: "方案演示", color: "bg-violet-400" },
  { label: "商务谈判", color: "bg-amber-400" },
  { label: "合同签署", color: "bg-emerald-400" },
];

export function LoginForm() {
  const { user, login } = useAuth();
  const router = useRouter();
  const searchParams = useSearchParams();
  const rawNext = searchParams.get("next");
  const next = rawNext && rawNext.startsWith("/") ? rawNext : "/workbench";

  const [email, setEmail] = useState("sales@bizflow.dev");
  const [password, setPassword] = useState("Sales123!");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (!user) return;
    router.replace(user.role_code === "hr_ops" ? "/workbench" : next);
  }, [user, next, router]);

  async function onSubmit(event: React.FormEvent) {
    event.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      await login(email.trim(), password);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "登录失败，请稍后重试");
    } finally {
      setSubmitting(false);
    }
  }

  function applyDemo(account: (typeof DEMO_ACCOUNTS)[number]) {
    setEmail(account.email);
    setPassword(account.password);
    setError(null);
  }

  return (
    <div className="grid min-h-screen lg:grid-cols-[1.05fr_1fr]">
      <aside className="relative hidden overflow-hidden bg-slate-950 p-12 text-white lg:flex lg:flex-col lg:justify-between">
        <div className="absolute inset-0 bg-grid opacity-40" />
        <div className="absolute -left-24 top-24 h-72 w-72 rounded-full bg-indigo-500/30 blur-3xl" />
        <div className="absolute -right-16 bottom-0 h-80 w-80 rounded-full bg-violet-500/20 blur-3xl" />

        <div className="relative">
          <div className="flex items-center gap-2">
            <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-white/10 ring-1 ring-white/20">
              <Workflow className="h-5 w-5 text-indigo-300" />
            </span>
            <span className="text-lg font-semibold tracking-tight">BizFlow AI</span>
          </div>

          <h1 className="mt-16 max-w-md text-4xl font-semibold leading-tight tracking-tight">
            把每一次拜访，
            <br />
            变成可确认的业务事实。
          </h1>
          <p className="mt-5 max-w-md text-sm leading-7 text-slate-300">
            拜访记录、商机阶段、金额与签约时间统一在一处确认。AI 只提出建议，业务事实由人确认。
          </p>

          <ul className="mt-10 space-y-4 text-sm text-slate-300">
            <li className="flex items-center gap-3">
              <Sparkles className="h-4 w-4 text-indigo-300" />
              字段级 AI 建议，人工逐项确认
            </li>
            <li className="flex items-center gap-3">
              <ShieldCheck className="h-4 w-4 text-emerald-300" />
              权限、数据范围与审计全程可追溯
            </li>
            <li className="flex items-center gap-3">
              <BarChart3 className="h-4 w-4 text-amber-300" />
              统一数据源驱动团队经营视图
            </li>
          </ul>
        </div>

        <div className="relative rounded-2xl border border-white/10 bg-white/5 p-4 backdrop-blur">
          <p className="text-xs text-slate-400">固定五阶段商机漏斗</p>
          <div className="mt-3 grid grid-cols-5 gap-2">
            {PIPELINE.map((stage) => (
              <div key={stage.label} className="rounded-lg bg-white/5 p-2 text-center">
                <div className={`mx-auto h-1.5 w-6 rounded-full ${stage.color}`} />
                <p className="mt-2 text-[10px] text-slate-300">{stage.label}</p>
              </div>
            ))}
          </div>
        </div>
      </aside>

      <main className="flex items-center justify-center px-5 py-12">
        <div className="w-full max-w-md">
          <div className="mb-8 flex items-center gap-2 lg:hidden">
            <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-indigo-600 text-white">
              <Workflow className="h-5 w-5" />
            </span>
            <span className="text-lg font-semibold tracking-tight">BizFlow AI</span>
          </div>

          <div className="rounded-2xl border border-slate-200 bg-white p-7 shadow-sm">
            <h2 className="text-xl font-semibold tracking-tight">登录工作台</h2>
            <p className="mt-1 text-sm text-slate-500">
              使用演示账号进入 P1 业务闭环。
            </p>

            <form className="mt-6 space-y-4" onSubmit={onSubmit}>
              {error ? <Alert>{error}</Alert> : null}
              <Field label="邮箱">
                <Input
                  type="email"
                  value={email}
                  onChange={(event) => setEmail(event.target.value)}
                  autoComplete="username"
                  required
                />
              </Field>
              <Field label="密码">
                <Input
                  type="password"
                  value={password}
                  onChange={(event) => setPassword(event.target.value)}
                  autoComplete="current-password"
                  required
                />
              </Field>
              <Button type="submit" className="w-full" loading={submitting}>
                登录
                <ArrowRight className="h-4 w-4" />
              </Button>
            </form>

            <div className="mt-6 border-t border-slate-100 pt-5">
              <p className="text-xs font-medium text-slate-500">演示账号</p>
              <div className="mt-3 space-y-2">
                {DEMO_ACCOUNTS.map((account) => (
                  <button
                    key={account.email}
                    type="button"
                    onClick={() => applyDemo(account)}
                    className="flex w-full items-center justify-between rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-left transition hover:border-indigo-200 hover:bg-indigo-50/40"
                  >
                    <div>
                      <p className="text-xs font-medium text-slate-800">
                        {account.label}
                      </p>
                      <p className="mt-0.5 text-[11px] text-slate-500">
                        {account.hint}
                      </p>
                    </div>
                    <span className="text-[11px] text-slate-400">
                      {account.email}
                    </span>
                  </button>
                ))}
              </div>
            </div>
          </div>

          <p className="mt-5 text-center text-[11px] text-slate-400">
            P1 演示 · 不调用任何 LLM · 数据范围在服务端校验
          </p>
        </div>
      </main>
    </div>
  );
}
