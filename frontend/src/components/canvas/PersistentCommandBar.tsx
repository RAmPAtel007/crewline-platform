"use client";

import React, { useState } from "react";
import { ArrowUp, Clock, Eye, FolderCode, Sparkles, Square } from "lucide-react";

interface PersistentCommandBarProps {
  activeRepo: string;
  onChangeRepo: (newRepo: string) => void;
  isRunning: boolean;
  activeStatus?: string;
  turnCount: number;
  onSubmitPrompt: (prompt: string) => Promise<void>;
  onStop?: () => void;
  /** Review mode: every generated change pauses for human approval before it is applied. */
  reviewMode?: boolean;
  onToggleReviewMode?: () => void;
}

const QUICK_ACTIONS = [
  { label: "Add unit tests", prompt: "Analyze the core modules in this repository and generate comprehensive unit tests covering edge cases and error handling" },
  { label: "Security audit", prompt: "Scan the codebase for security risks, token validation vulnerabilities, sensitive credential leaks, and injection flaws" },
  { label: "Optimize performance", prompt: "Profile and optimize performance bottlenecks, redundant database queries, and memory overhead across this codebase" },
  { label: "Write API docs", prompt: "Inspect public interfaces, endpoints, and data contracts to generate clean, structured Markdown documentation" },
];

export function PersistentCommandBar({
  activeRepo,
  onChangeRepo,
  isRunning,
  activeStatus,
  turnCount,
  onSubmitPrompt,
  onStop,
  reviewMode = false,
  onToggleReviewMode,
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
    <div className="pointer-events-none absolute inset-x-0 bottom-0 z-30 px-3 pb-3 sm:px-5 sm:pb-5">
      <div className="pointer-events-auto mx-auto w-full max-w-3xl">
        {/* Quick action chips (scroll sideways on small screens) */}
        <div className="relative mb-2">
          <div className="flex items-center gap-1.5 overflow-x-auto scrollbar-none [mask-image:linear-gradient(to_right,black_85%,transparent)] sm:[mask-image:none]">
            {QUICK_ACTIONS.map((action, i) => (
              <button
                key={action.label}
                type="button"
                disabled={isRunning}
                onClick={() => setPrompt(action.prompt)}
                className="inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-full border border-slate-200 bg-white/90 px-3 py-1.5 text-xs font-medium text-slate-600 shadow-xs backdrop-blur transition-all duration-200 animate-in fade-in slide-in-from-bottom-1 fill-mode-both hover:-translate-y-px hover:border-indigo-300 hover:text-indigo-700 disabled:pointer-events-none disabled:opacity-50"
                style={{ animationDelay: `${i * 50}ms` }}
              >
                <Sparkles className="h-3 w-3 text-indigo-400" />
                {action.label}
              </button>
            ))}
          </div>
        </div>

        {/* Prompt box */}
        <div
          className={`overflow-hidden rounded-2xl border bg-white/95 shadow-xl shadow-slate-900/[0.08] backdrop-blur-md transition-[border-color,box-shadow] duration-300 focus-within:border-indigo-400 focus-within:shadow-indigo-500/15 focus-within:ring-4 focus-within:ring-indigo-100 ${
            isRunning ? "border-indigo-200" : "border-slate-200"
          }`}
        >
          {isRunning && (
            <div className="h-0.5 w-full overflow-hidden bg-indigo-100">
              <div className="h-full w-1/3 animate-[beam_1.6s_ease-in-out_infinite] bg-gradient-to-r from-transparent via-indigo-500 to-transparent [position:relative]" />
            </div>
          )}
          <form onSubmit={handleSubmit} className="p-2.5 sm:p-3">
            <textarea
              rows={2}
              value={prompt}
              onChange={(e) => setPrompt(e.target.value)}
              onKeyDown={handleKeyDown}
              disabled={isRunning}
              aria-label="Instructions for Crewline"
              placeholder={isRunning ? "Agents are working… press Stop to halt them" : "Describe what to build or fix…"}
              className="w-full resize-none border-none bg-transparent px-1 text-base leading-relaxed text-slate-800 outline-none placeholder:text-slate-400 disabled:opacity-60 sm:text-sm"
            />

            <div className="flex items-center justify-between gap-2 border-t border-slate-100 pt-2">
              <div className="flex min-w-0 items-center gap-2">
                {isEditingRepo ? (
                  <div className="flex min-w-0 items-center gap-1">
                    <input
                      type="text"
                      value={repoInput}
                      onChange={(e) => setRepoInput(e.target.value)}
                      onBlur={handleSaveRepo}
                      onKeyDown={(e) => e.key === "Enter" && handleSaveRepo()}
                      autoFocus
                      aria-label="Repository path"
                      className="w-40 min-w-0 rounded-lg border border-indigo-300 bg-white px-2 py-1 font-mono text-base text-slate-700 outline-none sm:w-56 sm:text-xs"
                    />
                    <button type="button" onClick={handleSaveRepo} className="rounded-lg bg-indigo-600 px-2 py-1 text-xs font-semibold text-white">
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
                    className="inline-flex min-w-0 items-center gap-1.5 rounded-full border border-slate-200 bg-slate-50 px-2.5 py-1 text-xs text-slate-600 transition-colors hover:border-indigo-300 hover:bg-indigo-50/60"
                    title="Change the target repository"
                  >
                    <FolderCode className="h-3.5 w-3.5 shrink-0 text-slate-400" />
                    <span className="max-w-[120px] truncate font-mono text-[11px] sm:max-w-[220px]">{activeRepo}</span>
                    <span className="shrink-0 text-[11px] font-semibold text-indigo-600">Switch</span>
                  </button>
                )}

                {turnCount > 0 && <span className="hidden font-mono text-[11px] text-slate-400 sm:inline">Turn #{turnCount}</span>}
              </div>

              <div className="flex shrink-0 items-center gap-2">
                {activeStatus === "WAITING_APPROVAL" && (
                  <span className="inline-flex items-center gap-1 rounded-full border border-amber-300 bg-amber-50 px-2 py-0.5 text-[11px] font-bold text-amber-700 animate-pulse">
                    <Clock className="h-3 w-3" /> <span className="hidden sm:inline">Approval needed</span>
                  </span>
                )}
                {onToggleReviewMode && (
                  <button
                    type="button"
                    role="switch"
                    aria-checked={reviewMode}
                    onClick={onToggleReviewMode}
                    title={
                      reviewMode
                        ? "Review mode on: every change waits for your approval before it is applied"
                        : "Review mode off: only risky changes wait for approval"
                    }
                    className={`inline-flex h-7 items-center gap-1.5 rounded-full border px-2.5 text-[11px] font-semibold transition-colors ${
                      reviewMode
                        ? "border-indigo-300 bg-indigo-50 text-indigo-700"
                        : "border-slate-200 bg-white text-slate-500 hover:border-slate-300 hover:text-slate-700"
                    }`}
                  >
                    <Eye className="h-3.5 w-3.5" />
                    <span className="hidden sm:inline">Review</span>
                    <span
                      className={`relative h-3.5 w-6 rounded-full transition-colors ${reviewMode ? "bg-indigo-500" : "bg-slate-300"}`}
                      aria-hidden
                    >
                      <span
                        className={`absolute top-0.5 h-2.5 w-2.5 rounded-full bg-white shadow transition-all ${reviewMode ? "left-3" : "left-0.5"}`}
                      />
                    </span>
                  </button>
                )}
                <span className="hidden text-[11px] text-slate-400 xl:inline">
                  <kbd className="rounded border border-slate-200 bg-slate-50 px-1 font-sans">Enter</kbd> to send
                </span>

                {isRunning ? (
                  <button
                    type="button"
                    onClick={onStop}
                    className="flex h-9 w-9 items-center justify-center rounded-xl bg-rose-600 text-white shadow-sm transition-all hover:bg-rose-500 active:scale-95"
                    title="Stop execution"
                    aria-label="Stop execution"
                  >
                    <Square className="h-3.5 w-3.5 fill-current" />
                  </button>
                ) : (
                  <button
                    type="submit"
                    disabled={!prompt.trim()}
                    className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-500 to-violet-600 text-white shadow-md shadow-indigo-500/30 transition-all duration-200 hover:-translate-y-px hover:shadow-lg active:scale-95 disabled:translate-y-0 disabled:from-slate-300 disabled:to-slate-300 disabled:shadow-none"
                    title="Send"
                    aria-label="Send"
                  >
                    <ArrowUp className="h-4 w-4" />
                  </button>
                )}
              </div>
            </div>
          </form>
        </div>
      </div>
    </div>
  );
}
