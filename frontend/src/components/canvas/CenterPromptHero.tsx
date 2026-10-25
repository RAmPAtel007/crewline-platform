"use client";

import React, { useState } from "react";
import {
  Sparkles,
  Play,
  FolderCode,
  Cpu,
  Layers,
  ChevronDown,
  History,
  RotateCcw,
  CheckCircle2,
  Clock,
  XCircle,
  Plus,
  ArrowRight,
  GitBranch,
} from "lucide-react";

interface CenterPromptHeroProps {
  isDocked: boolean;
  activeTaskDescription?: string;
  activeRepoUrl?: string;
  activeStatus?: string;
  attempts?: number;
  maxAttempts?: number;
  onLaunchTask: (
    taskDescription: string,
    repoPath: string,
    targetType: "software" | "esp32",
    maxAttempts: number
  ) => Promise<void>;
  onNewTaskClick: () => void;
  onOpenHistory: () => void;
  totalRuns: number;
}

const STARTER_PROMPTS = [
  {
    icon: "🐼",
    title: "Multi-Agent Landing Page",
    task: "Build an interactive HTML landing page with a hero picture of a futuristic robot, styling, and navigation",
    repo: "toy_repos/math_calculator",
  },
  {
    icon: "🧮",
    title: "Fix Math Calculator Bug",
    task: "Fix the divide function in calc.py to properly divide a by b and raise ValueError('Cannot divide by zero') when b is 0",
    repo: "toy_repos/math_calculator",
  },
  {
    icon: "🔒",
    title: "Security & Auth Audit",
    task: "Refactor auth_token.py to enforce expiration checks and prevent expired tokens from bypassing verification",
    repo: "toy_repos/math_calculator",
  },
];

export function CenterPromptHero({
  isDocked,
  activeTaskDescription,
  activeRepoUrl,
  activeStatus,
  attempts = 1,
  maxAttempts = 3,
  onLaunchTask,
  onNewTaskClick,
  onOpenHistory,
  totalRuns,
}: CenterPromptHeroProps) {
  const [prompt, setPrompt] = useState("");
  const [repoPath, setRepoPath] = useState("toy_repos/math_calculator");
  const [targetType, setTargetType] = useState<"software" | "esp32">("software");
  const [attemptLimit, setAttemptLimit] = useState(3);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [showConfig, setShowConfig] = useState(false);

  const handleLaunch = async (customPrompt?: string, customRepo?: string) => {
    const finalPrompt = (customPrompt || prompt).trim();
    if (!finalPrompt || isSubmitting) return;

    setIsSubmitting(true);
    try {
      await onLaunchTask(
        finalPrompt,
        (customRepo || repoPath).trim(),
        targetType,
        attemptLimit
      );
      setPrompt("");
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) {
      e.preventDefault();
      handleLaunch();
    }
  };

  // 1. DOCKED TOP BAR (When workflow is active)
  if (isDocked) {
    return (
      <header className="fixed top-0 left-0 right-0 z-40 bg-white/95 backdrop-blur-md border-b border-slate-200/90 px-5 py-2.5 shadow-sm transition-all duration-500 ease-in-out">
        <div className="max-w-7xl mx-auto flex items-center justify-between gap-4">
          {/* Left: Brand + Active Task Pill */}
          <div className="flex items-center gap-3 min-w-0">
            <div className="flex items-center gap-2 shrink-0">
              <div className="w-8 h-8 rounded-xl bg-gradient-to-tr from-blue-600 to-indigo-600 flex items-center justify-center text-white shadow-sm shadow-blue-500/20">
                <Sparkles className="w-4 h-4" />
              </div>
              <span className="font-bold text-slate-800 text-sm tracking-tight hidden sm:inline">
                Crewline
              </span>
            </div>

            <div className="h-4 w-px bg-slate-200 shrink-0 hidden sm:block" />

            {/* Task Summary Badge */}
            <div className="flex items-center gap-2 min-w-0">
              <span className="text-xs font-semibold text-slate-800 truncate max-w-md lg:max-w-xl">
                {activeTaskDescription || "Autonomous Multi-Agent Workflow"}
              </span>

              {activeRepoUrl && (
                <span className="hidden md:inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-slate-100 border border-slate-200 text-slate-600 text-[11px] font-mono shrink-0">
                  <FolderCode className="w-3 h-3 text-slate-400" />
                  {activeRepoUrl}
                </span>
              )}
            </div>
          </div>

          {/* Right: Status Pill & Controls */}
          <div className="flex items-center gap-2.5 shrink-0">
            {/* Status Indicator */}
            {activeStatus === "RUNNING" && (
              <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-blue-50 border border-blue-200 text-blue-700 text-xs font-semibold">
                <span className="w-2 h-2 rounded-full bg-blue-600 animate-pulse" />
                Running (Attempt {attempts}/{maxAttempts})
              </span>
            )}
            {activeStatus === "WAITING_APPROVAL" && (
              <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-amber-50 border border-amber-300 text-amber-700 text-xs font-bold animate-pulse">
                <Clock className="w-3.5 h-3.5" />
                Waiting Approval
              </span>
            )}
            {activeStatus === "SUCCESS" && (
              <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-emerald-50 border border-emerald-200 text-emerald-700 text-xs font-semibold">
                <CheckCircle2 className="w-3.5 h-3.5" />
                Passed
              </span>
            )}
            {activeStatus === "FAILED" && (
              <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-rose-50 border border-rose-200 text-rose-700 text-xs font-semibold">
                <XCircle className="w-3.5 h-3.5" />
                Failed
              </span>
            )}

            {/* History Feed Drawer Button */}
            <button
              onClick={onOpenHistory}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-700 text-xs font-medium border border-slate-200/80 transition-colors cursor-pointer"
              title="View Run History"
            >
              <History className="w-3.5 h-3.5 text-slate-500" />
              <span className="hidden sm:inline">Runs</span>
              <span className="px-1.5 py-0.2 rounded-full bg-slate-200 text-[10px] font-bold">
                {totalRuns}
              </span>
            </button>

            {/* Launch New Task Button */}
            <button
              onClick={onNewTaskClick}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-blue-600 hover:bg-blue-500 text-white text-xs font-semibold shadow-sm transition-all cursor-pointer"
            >
              <Plus className="w-3.5 h-3.5" />
              <span>New Task</span>
            </button>
          </div>
        </div>
      </header>
    );
  }

  // 2. CENTER HERO PROMPT (Initial state or when composing a new task)
  return (
    <div className="absolute inset-0 z-30 flex flex-col items-center justify-center p-4 bg-slate-50/70 backdrop-blur-[2px] transition-all duration-500 ease-in-out">
      <div className="w-full max-w-2xl flex flex-col items-center">
        {/* Top Header Badge */}
        <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-blue-50 border border-blue-200/80 text-blue-700 text-xs font-medium mb-4 shadow-sm">
          <Sparkles className="w-3.5 h-3.5 text-blue-600" />
          <span>Autonomous Multi-Agent Engineering Engine</span>
        </div>

        {/* Main Title */}
        <h1 className="text-2xl sm:text-3xl font-extrabold text-slate-800 tracking-tight text-center mb-2">
          What would you like the fleet to build?
        </h1>
        <p className="text-xs sm:text-sm text-slate-500 text-center max-w-lg mb-6">
          Write any engineering prompt. Crewline indexes your codebase, spawns specialized sub-agents, and runs sandboxed tests.
        </p>

        {/* Floating Composer Card */}
        <div className="w-full bg-white rounded-2xl border border-slate-200/90 shadow-xl overflow-hidden transition-all focus-within:border-blue-500 focus-within:ring-4 focus-within:ring-blue-100">
          <div className="p-4">
            <textarea
              rows={3}
              value={prompt}
              onChange={(e) => setPrompt(e.target.value)}
              onKeyDown={handleKeyDown}
              placeholder="e.g. Build an interactive HTML landing page with a hero picture of a panda, or Fix the divide by zero bug in calc.py..."
              className="w-full resize-none border-none outline-none text-slate-800 placeholder-slate-400 text-sm leading-relaxed bg-transparent"
              autoFocus
            />
          </div>

          {/* Quick Parameters Bar */}
          <div className="px-4 py-2.5 bg-slate-50 border-t border-slate-100 flex flex-wrap items-center justify-between gap-3 text-xs">
            {/* Left Options */}
            <div className="flex flex-wrap items-center gap-2">
              {/* Target Repository Pill */}
              <div className="flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-white border border-slate-200 text-slate-700 font-mono text-[11px]">
                <FolderCode className="w-3.5 h-3.5 text-slate-400" />
                <input
                  type="text"
                  value={repoPath}
                  onChange={(e) => setRepoPath(e.target.value)}
                  className="bg-transparent border-none outline-none text-slate-700 text-[11px] w-48 font-mono"
                  placeholder="Target repo path..."
                />
              </div>

              {/* Target Type Switcher */}
              <button
                type="button"
                onClick={() => setTargetType(targetType === "software" ? "esp32" : "software")}
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-white border border-slate-200 hover:border-slate-300 text-slate-700 text-[11px] transition-colors cursor-pointer"
              >
                <Cpu className="w-3.5 h-3.5 text-slate-400" />
                <span className="capitalize">{targetType}</span>
              </button>

              {/* Attempts */}
              <div className="flex items-center gap-1 px-2.5 py-1 rounded-lg bg-white border border-slate-200 text-slate-700 text-[11px]">
                <RotateCcw className="w-3.5 h-3.5 text-slate-400" />
                <span>{attemptLimit} Attempts</span>
              </div>
            </div>

            {/* Submit Action */}
            <div className="flex items-center gap-2 ml-auto">
              <span className="text-[10px] text-slate-400 hidden sm:inline font-mono">
                Ctrl+Enter
              </span>
              <button
                type="button"
                onClick={() => handleLaunch()}
                disabled={!prompt.trim() || isSubmitting}
                className="inline-flex items-center gap-1.5 px-4 py-1.5 rounded-xl bg-blue-600 hover:bg-blue-500 disabled:opacity-40 disabled:hover:bg-blue-600 text-white font-semibold text-xs shadow-md shadow-blue-500/20 transition-all cursor-pointer"
              >
                <span>Run Workflow</span>
                <ArrowRight className="w-3.5 h-3.5" />
              </button>
            </div>
          </div>
        </div>

        {/* Starter Prompt Chips */}
        <div className="w-full mt-6">
          <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400 text-center mb-3">
            Or test with a sample objective
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
            {STARTER_PROMPTS.map((item, idx) => (
              <button
                key={idx}
                type="button"
                onClick={() => {
                  setPrompt(item.task);
                  setRepoPath(item.repo);
                  handleLaunch(item.task, item.repo);
                }}
                className="p-3 rounded-xl bg-white hover:bg-blue-50/50 border border-slate-200 hover:border-blue-300 text-left transition-all shadow-sm hover:shadow group cursor-pointer"
              >
                <div className="flex items-center gap-2 mb-1">
                  <span className="text-base">{item.icon}</span>
                  <span className="text-xs font-semibold text-slate-800 group-hover:text-blue-600 transition-colors">
                    {item.title}
                  </span>
                </div>
                <p className="text-[11px] text-slate-500 line-clamp-2 leading-relaxed">
                  {item.task}
                </p>
              </button>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}