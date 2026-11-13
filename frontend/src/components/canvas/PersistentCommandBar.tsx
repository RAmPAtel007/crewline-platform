"use client";

import React, { useState } from "react";
import {
  Send,
  Sparkles,
  ArrowUp,
  FolderCode,
  RotateCcw,
  CheckCircle2,
  Clock,
  Loader2,
  GitBranch,
  ShieldAlert,
  Square,
} from "lucide-react";

interface PersistentCommandBarProps {
  activeRepo: string;
  onChangeRepo: (newRepo: string) => void;
  isRunning: boolean;
  activeStatus?: string;
  turnCount: number;
  onSubmitPrompt: (prompt: string) => Promise<void>;
  onStop?: () => void;
}

const QUICK_ACTIONS = [
  { label: "Refactor & Add Unit Tests", prompt: "Analyze the core modules in this repository and generate comprehensive unit tests covering edge cases and error handling" },
  { label: "Audit Security & Auth", prompt: "Scan the codebase for security risks, token validation vulnerabilities, sensitive credential leaks, and injection flaws" },
  { label: "Optimize Performance", prompt: "Profile and optimize performance bottlenecks, redundant database queries, and memory overhead across this codebase" },
  { label: "Generate API Documentation", prompt: "Inspect public interfaces, endpoints, and data contracts to generate clean, structured Markdown documentation" },
];

export function PersistentCommandBar({
  activeRepo,
  onChangeRepo,
  isRunning,
  activeStatus,
  turnCount,
  onSubmitPrompt,
  onStop,
}: PersistentCommandBarProps) {
  const [prompt, setPrompt] = useState("");
  const [isEditingRepo, setIsEditingRepo] = useState(false);
  const [repoInput, setRepoInput] = useState(activeRepo);

  const handleSubmit = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    const clean = prompt.trim();
    if (!clean || isRunning) return;

    setPrompt("");
    await onSubmitPrompt(clean);
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSubmit();
    }
  };

  const handleSaveRepo = () => {
    if (repoInput.trim()) {
      onChangeRepo(repoInput.trim());
    }
    setIsEditingRepo(false);
  };

  return (
    <div className="fixed bottom-6 left-1/2 -translate-x-1/2 w-full max-w-3xl z-40 px-4">
      {/* Quick Action Chips */}
      <div className="flex items-center gap-1.5 overflow-x-auto pb-2 scrollbar-none mb-1">
        {QUICK_ACTIONS.map((action, i) => (
          <button
            key={i}
            type="button"
            disabled={isRunning}
            onClick={() => {
              setPrompt(action.prompt);
            }}
            className="px-2.5 py-1 rounded-full bg-white/90 hover:bg-blue-50 border border-slate-200 hover:border-blue-300 text-slate-700 hover:text-blue-700 text-[11px] font-medium shadow-xs transition-all whitespace-nowrap cursor-pointer shrink-0 disabled:opacity-50"
          >
            {action.label}
          </button>
        ))}
      </div>

      {/* Main Command Input Box */}
      <div className="bg-white/95 backdrop-blur-md rounded-2xl border border-slate-200/90 shadow-xl shadow-slate-900/5 overflow-hidden transition-all focus-within:border-blue-500 focus-within:ring-4 focus-within:ring-blue-100">
        <form onSubmit={handleSubmit} className="p-3">
          <textarea
            rows={2}
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
            onKeyDown={handleKeyDown}
            disabled={isRunning}
            placeholder={
              isRunning
                ? "Fleet is executing... click Stop to halt execution immediately"
                : `Instruct Crewline in '${activeRepo}'... (Enter to send, Shift+Enter for newline)`
            }
            className="w-full resize-none border-none outline-none text-slate-800 placeholder-slate-400 text-xs sm:text-sm leading-relaxed bg-transparent disabled:opacity-60"
          />

          {/* Bottom Bar Controls */}
          <div className="pt-2 border-t border-slate-100 flex items-center justify-between gap-2 text-xs">
            {/* Active Repo Pill */}
            <div className="flex items-center gap-1.5">
              {isEditingRepo ? (
                <div className="flex items-center gap-1">
                  <input
                    type="text"
                    value={repoInput}
                    onChange={(e) => setRepoInput(e.target.value)}
                    onBlur={handleSaveRepo}
                    onKeyDown={(e) => e.key === "Enter" && handleSaveRepo()}
                    autoFocus
                    className="px-2 py-0.5 rounded border border-blue-400 font-mono text-[11px] text-slate-700 bg-white outline-none w-48"
                  />
                  <button
                    type="button"
                    onClick={handleSaveRepo}
                    className="px-2 py-0.5 rounded bg-blue-600 text-white text-[10px] font-semibold"
                  >
                    Save
                  </button>
                </div>
              ) : (
                <button
                  type="button"
                  onClick={() => {
                    setRepoInput(activeRepo);
                    setIsEditingRepo(true);
                  }}
                  className="flex items-center gap-1 px-2.5 py-0.5 rounded-full bg-slate-100 hover:bg-slate-200 border border-slate-200 text-slate-600 font-mono text-[11px] transition-colors cursor-pointer"
                  title="Click to change target repository workspace"
                >
                  <FolderCode className="w-3 h-3 text-slate-400" />
                  <span className="truncate max-w-[200px]">{activeRepo}</span>
                  <span className="text-[10px] text-blue-600 font-semibold ml-1">Switch</span>
                </button>
              )}

              {turnCount > 0 && (
                <span className="text-[10.5px] font-mono text-slate-400 hidden sm:inline">
                  Turn #{turnCount}
                </span>
              )}
            </div>

            {/* Right: Submit / Stop Button */}
            <div className="flex items-center gap-2">
              {activeStatus === "WAITING_APPROVAL" && (
                <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-amber-50 text-amber-700 border border-amber-300 font-bold text-[10px] animate-pulse">
                  <Clock className="w-3 h-3" /> Action Required Above
                </span>
              )}

              {isRunning ? (
                <button
                  type="button"
                  onClick={onStop}
                  className="h-8 px-3 rounded-xl bg-rose-600 hover:bg-rose-500 active:bg-rose-700 text-white flex items-center gap-1.5 shadow-sm transition-all cursor-pointer text-xs font-semibold animate-pulse"
                  title="Stop Execution (Halt task & cancel run)"
                >
                  <Square className="w-3.5 h-3.5 fill-current" />
                  <span>Stop</span>
                </button>
              ) : (
                <button
                  type="submit"
                  disabled={!prompt.trim()}
                  className="w-8 h-8 rounded-xl bg-blue-600 hover:bg-blue-500 disabled:opacity-40 disabled:hover:bg-blue-600 text-white flex items-center justify-center shadow-sm transition-all cursor-pointer"
                  title="Send Command"
                >
                  <ArrowUp className="w-4 h-4" />
                </button>
              )}
            </div>
          </div>
        </form>
      </div>
    </div>
  );
}
