"use client";

import React from "react";
import Link from "next/link";
import {
  ArrowRight,
  Bot,
  CheckCircle2,
  Eye,
  FolderTree,
  GitBranch,
  History,
  KeyRound,
  Layers,
  Lock,
  MessageSquareText,
  RotateCcw,
  ShieldCheck,
  Terminal,
  Workflow,
  Zap,
} from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { SiteNav } from "@/components/landing/SiteNav";
import { PipelineDemo } from "@/components/landing/PipelineDemo";
import { LiveLog } from "@/components/landing/LiveLog";
import { Reveal } from "@/components/ui/Reveal";
import { SpotlightCard } from "@/components/ui/SpotlightCard";
import { Logo } from "@/components/ui/Logo";

const FEATURES = [
  {
    icon: Layers,
    title: "Multi-turn memory",
    body: "Refine work turn by turn. Crewline remembers earlier prompts, patches, test results and rollbacks for the whole session.",
    tone: "from-sky-500/20 to-sky-500/0 text-sky-300",
  },
  {
    icon: FolderTree,
    title: "Codebase indexing",
    body: "AST-based indexing maps functions, classes and imports, so agents work from your real code instead of guessing names.",
    tone: "from-cyan-500/20 to-cyan-500/0 text-cyan-300",
  },
  {
    icon: Bot,
    title: "Specialist agent fleet",
    body: "A supervisor splits the goal into parallel streams for scaffold, backend, frontend, docs and component specialists.",
    tone: "from-violet-500/20 to-violet-500/0 text-violet-300",
  },
  {
    icon: ShieldCheck,
    title: "Human-in-the-loop gate",
    body: "Deletions, workspace wipes and pushes pause for your approval, with the diff and the reason in front of you.",
    tone: "from-amber-500/20 to-amber-500/0 text-amber-300",
  },
  {
    icon: Terminal,
    title: "Self-healing test loop",
    body: "Every patch runs against your tests in a sandbox. Failures go back to the coder with the exact stack trace.",
    tone: "from-emerald-500/20 to-emerald-500/0 text-emerald-300",
  },
  {
    icon: Workflow,
    title: "Durable task queue",
    body: "Tasks queue up per repository, survive backend restarts, and recover automatically if a worker dies mid-run.",
    tone: "from-fuchsia-500/20 to-fuchsia-500/0 text-fuchsia-300",
  },
];

const STEPS = [
  { icon: MessageSquareText, title: "Describe the goal", body: "Type what you want in plain English, in the repo you choose." },
  { icon: Bot, title: "Agents plan the work", body: "The supervisor reads your codebase and splits the task into streams." },
  { icon: Terminal, title: "Code & verify", body: "Specialists write patches; the sandbox runs your tests until they pass." },
  { icon: GitBranch, title: "Review & ship", body: "Risky steps wait for you. Verified work is committed, and pushed if you ask." },
];

const STATS = [
  { value: "6", label: "specialist agents" },
  { value: "1", label: "human approval gate" },
  { value: "Auto", label: "rollback on failure" },
  { value: "Live", label: "sync to every screen" },
];

const SECURITY = [
  { icon: Eye, title: "Approval before risky actions", body: "Wipes, folder deletes and pushes are held until a human approves them." },
  { icon: RotateCcw, title: "Clean rollback", body: "Stopped or failed tasks reset the repo, and you can rewind to any earlier turn." },
  { icon: KeyRound, title: "Secret scanning", body: "Patches are scanned for API keys, tokens and private keys before they land." },
  { icon: Lock, title: "Hashed credentials", body: "Passwords are stored as salted PBKDF2-SHA256 hashes, never in plain text." },
];

export default function LandingPage() {
  const { user } = useAuth();

  return (
    <div className="relative min-h-screen overflow-x-hidden bg-slate-950 text-slate-100">
      <SiteNav userName={user?.name} />

      {/* ───────────── Hero ───────────── */}
      <section className="relative isolate">
        <div className="absolute inset-0 -z-10 overflow-hidden">
          <div className="aurora-blob -left-40 -top-40 h-[520px] w-[520px] bg-indigo-600/50" />
          <div className="aurora-blob -right-32 top-10 h-[460px] w-[460px] bg-sky-500/35 [animation-delay:-6s]" />
          <div className="aurora-blob left-1/3 top-72 h-[380px] w-[380px] bg-fuchsia-600/30 [animation-delay:-12s]" />
          <div className="bg-dot-grid absolute inset-0" />
          <div className="absolute inset-x-0 bottom-0 h-40 bg-gradient-to-b from-transparent to-slate-950" />
        </div>

        <div className="mx-auto max-w-7xl px-4 pb-20 pt-14 text-center sm:px-6 sm:pt-20 lg:px-8 lg:pb-28 lg:pt-24">
          <a
            href="#pipeline"
            className="group mx-auto inline-flex max-w-full items-center gap-2 rounded-full border border-indigo-400/20 bg-indigo-500/10 py-1 pl-1 pr-3 text-xs text-indigo-200 animate-fade-up transition-colors hover:border-indigo-400/40"
          >
            <span className="rounded-full bg-indigo-500 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-white">New</span>
            <span className="truncate">Durable task queue with crash recovery</span>
            <ArrowRight className="h-3.5 w-3.5 shrink-0 transition-transform group-hover:translate-x-0.5" />
          </a>

          <h1
            className="mx-auto mt-7 max-w-4xl text-balance font-display text-[2.6rem] font-extrabold leading-[1.05] tracking-tight text-white animate-fade-up sm:text-6xl lg:text-7xl"
            style={{ animationDelay: "80ms" }}
          >
            Ship software with <span className="text-gradient">AI agent fleets</span> you can trust
          </h1>

          <p
            className="mx-auto mt-6 max-w-2xl text-balance text-base leading-relaxed text-slate-400 animate-fade-up sm:text-lg"
            style={{ animationDelay: "160ms" }}
          >
            Crewline turns a plain-English goal into a team of agents that plan, write, test and review code in your repo, and
            stops to ask you before anything risky.
          </p>

          <div
            className="mx-auto mt-9 flex max-w-md flex-col items-stretch gap-3 animate-fade-up sm:max-w-none sm:flex-row sm:items-center sm:justify-center"
            style={{ animationDelay: "240ms" }}
          >
            <Link
              href="/dashboard"
              className="btn-shine group inline-flex items-center justify-center gap-2 rounded-2xl bg-gradient-to-r from-indigo-500 to-violet-500 px-6 py-3.5 text-[15px] font-semibold text-white shadow-glow-lg transition-transform duration-300 ease-out-expo hover:-translate-y-0.5"
            >
              Launch workspace
              <ArrowRight className="h-4 w-4 transition-transform group-hover:translate-x-1" />
            </Link>
            {!user && (
              <Link
                href="/signup"
                className="glass inline-flex items-center justify-center rounded-2xl px-6 py-3.5 text-[15px] font-medium text-slate-100 transition-colors hover:bg-white/[0.07]"
              >
                Create free account
              </Link>
            )}
          </div>

          <p className="mt-5 text-xs text-slate-500 animate-fade-up" style={{ animationDelay: "320ms" }}>
            Plan · Code · Test · Review · Ship
          </p>

          <div id="pipeline" className="mt-14 scroll-mt-24 animate-fade-up sm:mt-16" style={{ animationDelay: "380ms" }}>
            <PipelineDemo />
          </div>
        </div>
      </section>

      {/* ───────────── Stats ───────────── */}
      <section className="border-y border-white/[0.06] bg-white/[0.015]">
        <div className="mx-auto grid max-w-7xl grid-cols-2 gap-px px-4 sm:px-6 md:grid-cols-4 lg:px-8">
          {STATS.map((s, i) => (
            <Reveal key={s.label} delay={i * 80} className="px-2 py-8 text-center sm:py-10">
              <div className="font-display text-3xl font-extrabold text-white sm:text-4xl">{s.value}</div>
              <div className="mt-1 text-xs text-slate-400 sm:text-sm">{s.label}</div>
            </Reveal>
          ))}
        </div>
      </section>

      {/* ───────────── Features ───────────── */}
      <section id="features" className="relative scroll-mt-16 py-20 sm:py-28">
        <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
          <Reveal className="mx-auto max-w-2xl text-center">
            <span className="inline-flex items-center gap-1.5 rounded-full border border-sky-400/20 bg-sky-500/10 px-3 py-1 text-xs font-medium text-sky-300">
              <Zap className="h-3.5 w-3.5" /> Built for real codebases
            </span>
            <h2 className="mt-5 text-balance font-display text-3xl font-extrabold tracking-tight text-white sm:text-5xl">
              Precise, safe and observable by design
            </h2>
            <p className="mt-4 text-balance text-base text-slate-400">
              Most AI code generators guess file paths and break things. Crewline treats engineering as a verified, inspectable
              system.
            </p>
          </Reveal>

          <div className="mt-14 grid gap-4 sm:grid-cols-2 lg:grid-cols-3 lg:gap-5">
            {FEATURES.map((f, i) => {
              const Icon = f.icon;
              return (
                <Reveal key={f.title} delay={(i % 3) * 90}>
                  <SpotlightCard className="h-full p-6 sm:p-7">
                    <div className={`inline-flex h-11 w-11 items-center justify-center rounded-2xl bg-gradient-to-b ring-1 ring-white/10 ${f.tone}`}>
                      <Icon className="h-5 w-5" />
                    </div>
                    <h3 className="mt-5 font-display text-lg font-bold text-white">{f.title}</h3>
                    <p className="mt-2 text-sm leading-relaxed text-slate-400">{f.body}</p>
                  </SpotlightCard>
                </Reveal>
              );
            })}
          </div>
        </div>
      </section>

      {/* ───────────── How it works ───────────── */}
      <section id="how-it-works" className="relative scroll-mt-16 border-t border-white/[0.06] py-20 sm:py-28">
        <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
          <Reveal className="mx-auto max-w-2xl text-center">
            <h2 className="text-balance font-display text-3xl font-extrabold tracking-tight text-white sm:text-5xl">From prompt to verified commit</h2>
            <p className="mt-4 text-base text-slate-400">Four steps, every one of them visible on the live canvas.</p>
          </Reveal>

          <ol className="relative mt-14 grid gap-6 md:grid-cols-4 md:gap-5">
            <li
              aria-hidden="true"
              className="pointer-events-none absolute bottom-2 left-[22px] top-2 w-px bg-gradient-to-b from-indigo-500/60 via-violet-500/40 to-transparent md:bottom-auto md:left-0 md:right-0 md:top-[22px] md:h-px md:w-auto md:bg-gradient-to-r"
            />
            {STEPS.map((s, i) => {
              const Icon = s.icon;
              return (
                <Reveal as="li" key={s.title} delay={i * 110} className="relative flex gap-4 md:flex-col md:gap-5">
                  <span className="relative z-10 flex h-11 w-11 shrink-0 items-center justify-center rounded-2xl border border-indigo-400/30 bg-slate-950 text-indigo-300 shadow-glow">
                    <Icon className="h-5 w-5" />
                  </span>
                  <div>
                    <div className="font-mono text-[11px] uppercase tracking-[0.18em] text-indigo-300/80">Step {i + 1}</div>
                    <h3 className="mt-1 font-display text-lg font-bold text-white">{s.title}</h3>
                    <p className="mt-1.5 text-sm leading-relaxed text-slate-400">{s.body}</p>
                  </div>
                </Reveal>
              );
            })}
          </ol>
        </div>
      </section>

      {/* ───────────── Observability ───────────── */}
      <section className="relative overflow-hidden border-t border-white/[0.06] py-20 sm:py-28">
        <div className="aurora-blob -right-40 top-10 h-[420px] w-[420px] bg-violet-600/25" />
        <div className="mx-auto grid max-w-7xl items-center gap-12 px-4 sm:px-6 lg:grid-cols-2 lg:gap-16 lg:px-8">
          <Reveal>
            <span className="inline-flex items-center gap-1.5 rounded-full border border-violet-400/20 bg-violet-500/10 px-3 py-1 text-xs font-medium text-violet-300">
              <History className="h-3.5 w-3.5" /> Observable agent graph
            </span>
            <h2 className="mt-5 text-balance font-display text-3xl font-extrabold tracking-tight text-white sm:text-5xl">
              See every decision, live
            </h2>
            <p className="mt-4 text-base leading-relaxed text-slate-400">
              Click any node on the workflow canvas to see what the agent read, which sub-tasks it spawned, the exact diff, and the
              raw sandbox output. Updates stream in as they happen.
            </p>
            <ul className="mt-8 space-y-4">
              {[
                ["Symbol explorer", "Browse files, functions and docstrings from the codebase drawer."],
                ["Time travel", "Rewind the repo and the agents' memory to any earlier turn."],
                ["Real-time sync", "Every step, log line and approval request appears instantly."],
              ].map(([title, body]) => (
                <li key={title} className="flex gap-3">
                  <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-emerald-400" />
                  <div>
                    <div className="text-sm font-semibold text-white">{title}</div>
                    <div className="text-sm text-slate-400">{body}</div>
                  </div>
                </li>
              ))}
            </ul>
          </Reveal>
          <Reveal delay={120}>
            <LiveLog />
          </Reveal>
        </div>
      </section>

      {/* ───────────── Security ───────────── */}
      <section id="security" className="scroll-mt-16 border-t border-white/[0.06] py-20 sm:py-28">
        <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
          <Reveal className="mx-auto max-w-2xl text-center">
            <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-400/20 bg-emerald-500/10 px-3 py-1 text-xs font-medium text-emerald-300">
              <ShieldCheck className="h-3.5 w-3.5" /> Safe by default
            </span>
            <h2 className="mt-5 text-balance font-display text-3xl font-extrabold tracking-tight text-white sm:text-5xl">You stay in control</h2>
          </Reveal>
          <div className="mt-12 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {SECURITY.map((s, i) => {
              const Icon = s.icon;
              return (
                <Reveal key={s.title} delay={i * 80}>
                  <div className="glass h-full rounded-3xl p-6 transition-transform duration-300 ease-out-expo hover:-translate-y-1">
                    <Icon className="h-5 w-5 text-emerald-300" />
                    <h3 className="mt-4 font-semibold text-white">{s.title}</h3>
                    <p className="mt-1.5 text-sm leading-relaxed text-slate-400">{s.body}</p>
                  </div>
                </Reveal>
              );
            })}
          </div>
        </div>
      </section>

      {/* ───────────── CTA ───────────── */}
      <section className="px-4 pb-24 sm:px-6 lg:px-8">
        <Reveal className="relative mx-auto max-w-5xl overflow-hidden rounded-[32px] border border-indigo-400/20 bg-gradient-to-b from-indigo-950/70 to-slate-950 px-6 py-14 text-center sm:px-12 sm:py-20">
          <div className="aurora-blob -left-20 -top-24 h-72 w-72 bg-indigo-500/40" />
          <div className="aurora-blob -bottom-24 -right-16 h-72 w-72 bg-fuchsia-500/30 [animation-delay:-8s]" />
          <div className="relative">
            <h2 className="text-balance font-display text-3xl font-extrabold tracking-tight text-white sm:text-5xl">
              Put an agent fleet on your next feature
            </h2>
            <p className="mx-auto mt-4 max-w-xl text-balance text-base text-slate-300/90">
              Point Crewline at a repo, describe the goal, and watch it plan, write and verify the change.
            </p>
            <div className="mt-9 flex flex-col items-stretch justify-center gap-3 sm:flex-row sm:items-center">
              <Link
                href="/dashboard"
                className="btn-shine group inline-flex items-center justify-center gap-2 rounded-2xl bg-white px-6 py-3.5 text-[15px] font-semibold text-slate-900 transition-transform duration-300 ease-out-expo hover:-translate-y-0.5"
              >
                Launch workspace <ArrowRight className="h-4 w-4 transition-transform group-hover:translate-x-1" />
              </Link>
              {!user && (
                <Link
                  href="/signup"
                  className="inline-flex items-center justify-center rounded-2xl border border-white/15 px-6 py-3.5 text-[15px] font-medium text-white transition-colors hover:bg-white/10"
                >
                  Create free account
                </Link>
              )}
            </div>
          </div>
        </Reveal>
      </section>

      {/* ───────────── Footer ───────────── */}
      <footer className="border-t border-white/[0.06]">
        <div className="mx-auto flex max-w-7xl flex-col items-center justify-between gap-6 px-4 py-10 sm:flex-row sm:px-6 lg:px-8">
          <div className="flex flex-col items-center gap-2 sm:items-start">
            <Logo size="sm" />
            <p className="text-xs text-slate-500">Autonomous multi-agent software engineering.</p>
          </div>
          <nav className="flex flex-wrap items-center justify-center gap-x-6 gap-y-2 text-sm text-slate-400">
            <a href="#features" className="transition-colors hover:text-white">Features</a>
            <a href="#security" className="transition-colors hover:text-white">Security</a>
            <Link href="/login" className="transition-colors hover:text-white">Sign in</Link>
            <Link href="/dashboard" className="transition-colors hover:text-white">Workspace</Link>
          </nav>
          <p className="text-xs text-slate-600">© {new Date().getFullYear()} Crewline · Next.js & Convex</p>
        </div>
      </footer>
    </div>
  );
}
