"use client";

import { useState } from "react";
import { useQuery } from "convex/react";
import { api } from "convex/_generated/api";
import { Id } from "convex/_generated/dataModel";

import { Navbar } from "@/components/Navbar";
import { RunList, RunItem } from "@/components/RunList";
import { PipelineVisualizer } from "@/components/PipelineVisualizer";
import { DiffViewer } from "@/components/DiffViewer";
import { ApprovalBanner } from "@/components/ApprovalBanner";
import { LogTerminal } from "@/components/LogTerminal";
import { TaskModal } from "@/components/TaskModal";
import { GitSyncModal } from "@/components/GitSyncModal";
import { FolderCode, Sparkles, Github, GitPullRequest } from "lucide-react";

export default function DashboardPage() {
  const [isTaskModalOpen, setIsTaskModalOpen] = useState(false);
  const [isGitModalOpen, setIsGitModalOpen] = useState(false);
  const [selectedRunId, setSelectedRunId] = useState<string | null>(null);

  // 1. Real-Time Query: List of all runs
  const rawRuns = useQuery(api.runs.listRuns);
  const runs = (rawRuns || []) as unknown as RunItem[];

  // Select first run automatically if none selected
  const activeRunId = selectedRunId || (runs.length > 0 ? runs[0]._id : null);
  const selectedRun = runs.find((r) => r._id === activeRunId) || (runs.length > 0 ? runs[0] : null);

  // 2. Real-Time Query: Step telemetry for the active run
  const rawSteps = useQuery(
    api.steps.getStepsByRun,
    activeRunId ? { runId: activeRunId as Id<"runs"> } : "skip"
  );
  const steps = (rawSteps || []) as any[];

  return (
    <div className="h-screen flex flex-col bg-slate-950 text-slate-100 overflow-hidden font-sans">
      {/* Top Navigation */}
      <Navbar
        onOpenNewTask={() => setIsTaskModalOpen(true)}
        onOpenGitModal={() => setIsGitModalOpen(true)}
        totalRuns={runs.length}
      />

      {/* Main 3-Column Layout */}
      <div className="flex-1 flex overflow-hidden">
        {/* Left Column: Task History Feed (320px) */}
        <aside className="w-80 shrink-0 h-full hidden lg:block">
          <RunList
            runs={runs}
            selectedRunId={activeRunId}
            onSelectRun={(id) => setSelectedRunId(id)}
          />
        </aside>

        {/* Middle Column: Active Run Pipeline & Diff Viewer */}
        <main className="flex-1 flex flex-col h-full overflow-hidden border-r border-slate-800/80 bg-slate-950">
          {selectedRun ? (
            <>
              {/* Task Header info with Git Remote Sync Action */}
              <div className="p-5 border-b border-slate-800/80 bg-slate-900/40 flex items-start justify-between gap-4">
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2 text-xs font-mono text-slate-400 mb-1.5">
                    <FolderCode className="w-4 h-4 text-blue-400" />
                    <span className="text-slate-300 font-semibold truncate">{selectedRun.repoUrl}</span>
                    <span>&bull;</span>
                    <span className="capitalize">{selectedRun.targetType} Target</span>
                  </div>
                  <h2 className="text-sm sm:text-base font-semibold text-white leading-snug">
                    {selectedRun.taskDescription}
                  </h2>
                </div>

                <button
                  onClick={() => setIsGitModalOpen(true)}
                  className="shrink-0 flex items-center gap-2 px-3 py-1.5 rounded-xl bg-indigo-600/20 hover:bg-indigo-600/30 border border-indigo-500/30 text-indigo-300 text-xs font-semibold shadow-sm transition-all cursor-pointer"
                  title="Push, Pull, or open a Pull Request on GitHub"
                >
                  <Github className="w-4 h-4" />
                  <span>GitHub Sync</span>
                </button>
              </div>

              {/* State Machine Pipeline visualizer */}
              <PipelineVisualizer run={selectedRun} />

              {/* Verified Success Promotion Banner */}
              {selectedRun.status === "SUCCESS" && (
                <div className="mx-5 my-2.5 p-3 rounded-xl bg-gradient-to-r from-indigo-950/60 to-purple-950/60 border border-indigo-500/30 flex items-center justify-between">
                  <div className="flex items-center gap-2.5">
                    <div className="p-1.5 rounded-lg bg-indigo-500/20 text-indigo-300">
                      <GitPullRequest className="w-4 h-4" />
                    </div>
                    <div>
                      <div className="text-xs font-semibold text-white">Solution Verified & Ready</div>
                      <div className="text-[11px] text-indigo-300/80">Ready to pull, commit, push, or open a Pull Request on GitHub.</div>
                    </div>
                  </div>
                  <button
                    onClick={() => setIsGitModalOpen(true)}
                    className="px-3 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-semibold shadow-md shadow-indigo-500/20 transition-all cursor-pointer flex items-center gap-1.5"
                  >
                    <Github className="w-3.5 h-3.5" />
                    <span>Sync with GitHub</span>
                  </button>
                </div>
              )}

              {/* Human-in-the-Loop Risk Gate Banner */}
              <ApprovalBanner run={selectedRun} />

              {/* Unified Diff Viewer */}
              <div className="flex-1 overflow-hidden">
                <DiffViewer patch={selectedRun.appliedPatch} />
              </div>
            </>
          ) : (
            <div className="h-full flex flex-col items-center justify-center p-8 text-center text-slate-500 font-mono text-sm">
              <Sparkles className="w-10 h-10 text-blue-400/40 mb-3 animate-pulse" />
              <p className="text-slate-300 font-semibold mb-1">Welcome to Crewline</p>
              <p className="text-xs text-slate-500 max-w-sm mb-4">
                Launch an autonomous task run to watch the Coder & Tester multi-agent pipeline solve bugs in real-time.
              </p>
              <button
                onClick={() => setIsTaskModalOpen(true)}
                className="px-4 py-2 rounded-xl bg-blue-600 hover:bg-blue-500 text-white text-xs font-semibold shadow-lg shadow-blue-500/20 transition-all cursor-pointer"
              >
                Launch First Run
              </button>
            </div>
          )}
        </main>

        {/* Right Column: Step Telemetry & Pytest Console (380px) */}
        <aside className="w-96 shrink-0 h-full hidden xl:block">
          <LogTerminal
            steps={steps}
            testOutput={selectedRun?.testOutput}
            errorMessage={selectedRun?.errorMessage}
          />
        </aside>
      </div>

      {/* Task Initiation Modal */}
      <TaskModal
        isOpen={isTaskModalOpen}
        onClose={() => setIsTaskModalOpen(false)}
        onTaskStarted={(runId) => {
          if (runId) {
            setSelectedRunId(runId);
          }
        }}
      />

      {/* Git & GitHub Remote Manager Modal */}
      <GitSyncModal
        isOpen={isGitModalOpen}
        onClose={() => setIsGitModalOpen(false)}
        repoPath={selectedRun?.repoUrl || ""}
        taskDescription={selectedRun?.taskDescription}
      />
    </div>
  );
}
