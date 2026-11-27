"use client";

import React from "react";
import type { LucideIcon } from "lucide-react";
import { AlertCircle, Bot, CheckCircle2, GitBranch, ShieldCheck } from "lucide-react";
import { Logo } from "@/components/ui/Logo";

const HIGHLIGHTS = [
  { icon: Bot, text: "A supervisor plans the work and hands it to specialist agents" },
  { icon: ShieldCheck, text: "Risky actions wait for your approval, with the diff in front of you" },
  { icon: GitBranch, text: "Every turn is tested, committed, and can be rewound" },
];

/** Split-screen layout for the login and signup pages (brand panel hides on small screens). */
export function AuthShell({
  title,
  subtitle,
  children,
  footer,
}: {
  title: string;
  subtitle: string;
  children: React.ReactNode;
  footer: React.ReactNode;
}) {
  return (
    <div className="relative grid min-h-screen bg-slate-950 lg:grid-cols-[1.05fr_1fr]">
      {/* Brand panel */}
      <aside className="relative isolate hidden flex-col justify-between overflow-hidden border-r border-white/[0.06] p-12 lg:flex xl:p-16">
        <div className="absolute inset-0 -z-10">
          <div className="aurora-blob -left-24 -top-24 h-[460px] w-[460px] bg-indigo-600/50" />
          <div className="aurora-blob -bottom-32 right-0 h-[420px] w-[420px] bg-fuchsia-600/30 [animation-delay:-9s]" />
          <div className="bg-dot-grid absolute inset-0" />
        </div>

        <Logo />

        <div className="max-w-md">
          <h2 className="font-display text-4xl font-extrabold leading-tight tracking-tight text-white xl:text-5xl animate-fade-up">
            Your AI engineering crew, <span className="text-gradient">on call</span>.
          </h2>
          <ul className="mt-10 space-y-5">
            {HIGHLIGHTS.map((h, i) => {
              const Icon = h.icon;
              return (
                <li key={h.text} className="flex items-start gap-3.5 animate-fade-up" style={{ animationDelay: `${150 + i * 110}ms` }}>
                  <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-white/10 bg-white/[0.04] text-indigo-300">
                    <Icon className="h-[18px] w-[18px]" />
                  </span>
                  <span className="pt-1.5 text-[15px] leading-relaxed text-slate-300">{h.text}</span>
                </li>
              );
            })}
          </ul>

          {/* floating status card */}
          <div className="glass mt-12 inline-flex items-center gap-3 rounded-2xl px-4 py-3 shadow-2xl animate-float">
            <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-emerald-500/15 text-emerald-300">
              <CheckCircle2 className="h-5 w-5" />
            </span>
            <div>
              <div className="text-sm font-semibold text-white">Turn 3 verified</div>
              <div className="font-mono text-[11px] text-slate-400">pytest 12 passed · committed a3f9c21</div>
            </div>
          </div>
        </div>

        <p className="flex items-center gap-2 text-xs text-slate-500">
          <ShieldCheck className="h-3.5 w-3.5 text-emerald-400/80" />
          Passwords are stored as salted PBKDF2-SHA256 hashes.
        </p>
      </aside>

      {/* Form side */}
      <main className="relative isolate flex items-center justify-center overflow-hidden px-4 py-12 sm:px-8">
        <div className="absolute inset-0 -z-10 lg:hidden">
          <div className="aurora-blob -top-32 left-1/2 h-[380px] w-[380px] -translate-x-1/2 bg-indigo-600/40" />
        </div>

        <div className="w-full max-w-[420px] animate-fade-up">
          <div className="mb-10 flex justify-center lg:hidden">
            <Logo size="lg" />
          </div>
          <h1 className="font-display text-3xl font-extrabold tracking-tight text-white">{title}</h1>
          <p className="mt-2 text-[15px] text-slate-400">{subtitle}</p>
          <div className="mt-8">{children}</div>
          <p className="mt-8 text-center text-sm text-slate-400">{footer}</p>
        </div>
      </main>
    </div>
  );
}

interface AuthFieldProps extends React.InputHTMLAttributes<HTMLInputElement> {
  label: string;
  icon: LucideIcon;
  trailing?: React.ReactNode;
  hint?: React.ReactNode;
}

/** Labelled input with a leading icon that lights up on focus. */
export function AuthField({ label, icon: Icon, trailing, hint, className = "", ...props }: AuthFieldProps) {
  return (
    <label className="block">
      <span className="mb-1.5 block text-[13px] font-medium text-slate-300">{label}</span>
      <span className="group relative block">
        <Icon className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-500 transition-colors group-focus-within:text-indigo-300" />
        <input
          {...props}
          className={`h-12 w-full rounded-xl border border-white/10 bg-white/[0.03] pl-10 ${
            trailing ? "pr-12" : "pr-4"
          } text-base text-white outline-none transition-[border-color,background-color,box-shadow] duration-200 placeholder:text-slate-600 hover:border-white/20 focus:border-indigo-400/60 focus:bg-white/[0.05] focus:ring-4 focus:ring-indigo-500/15 sm:text-[15px] ${className}`}
        />
        {trailing && <span className="absolute right-1.5 top-1/2 -translate-y-1/2">{trailing}</span>}
      </span>
      {hint}
    </label>
  );
}

export function AuthError({ message }: { message: string }) {
  return (
    <div
      role="alert"
      className="mb-5 flex items-start gap-2.5 rounded-xl border border-rose-500/30 bg-rose-500/10 p-3.5 text-sm text-rose-200 animate-in fade-in slide-in-from-top-1 duration-200"
    >
      <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-300" />
      <span>{message}</span>
    </div>
  );
}

export function AuthDivider() {
  return (
    <div className="relative my-6" aria-hidden="true">
      <div className="absolute inset-0 flex items-center">
        <div className="w-full border-t border-white/10" />
      </div>
      <div className="relative flex justify-center">
        <span className="bg-slate-950 px-3 text-xs font-medium uppercase tracking-wider text-slate-500">or</span>
      </div>
    </div>
  );
}

export function SubmitButton({ loading, children }: { loading: boolean; children: React.ReactNode }) {
  return (
    <button
      type="submit"
      disabled={loading}
      className="btn-shine group mt-2 flex h-12 w-full items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-indigo-500 to-violet-500 text-[15px] font-semibold text-white shadow-glow transition-[transform,opacity] duration-300 ease-out-expo hover:-translate-y-0.5 disabled:translate-y-0 disabled:opacity-60"
    >
      {children}
    </button>
  );
}
