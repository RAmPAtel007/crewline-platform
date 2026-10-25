"use client";

import { RunItem } from "./RunList";
import { CheckCircle2, Code2, Cpu, FileSearch, Flame, Play, RotateCcw, ShieldCheck, ShieldAlert, Terminal, AlertCircle, Clock, UserCheck, FolderTree } from "lucide-react";

interface PipelineVisualizerProps {
  run: RunItem | null;
}

export function PipelineVisualizer({ run }: PipelineVisualizerProps) {
  if (!run) {
    return (
      <div className="p-8 text-center text-slate-500 font-mono text-sm">
        Select a task from the left sidebar to view its execution pipeline.
      </div>
    );
  }

  // Node state resolver
  const isRunning = run.status === "RUNNING";
  const isSuccess = run.status === "SUCCESS";
  const isRolledBack = run.status === "ROLLED_BACK";
  const isFailed = run.status === "FAILED";
  const isWaitingApproval = run.status === "WAITING_APPROVAL";

  const nodes = [
    {
      id: "indexer",
      label: "Codebase Intel",
      subtitle: "AST & Symbols",
      icon: FolderTree,
      status: "completed",
    },
    {
      id: "planner",
      label: "Supervisor",
      subtitle: "Plan & Decomp",
      icon: FileSearch,
      status: "completed",
    },
    {
      id: "coder",
      label: "Coder Agent",
      subtitle: "Unified Diff",
      icon: Code2,
      status: isRunning ? "active" : "completed",
    },
    {
      id: "reviewer",
      label: "Security Review",
      subtitle: "Secrets & AST Scan",
      icon: ShieldCheck,
      status: isRunning ? "active" : "completed",
    },
    {
      id: "approval",
      label: "HITL Gate",
      subtitle: isWaitingApproval ? "Approval Required" : "Evaluator Pass",
      icon: isWaitingApproval ? ShieldAlert : ShieldCheck,
      status: isWaitingApproval ? "waiting_approval" : "completed",
    },
    {
      id: "tester",
      label: run.targetType === "esp32" ? "PlatformIO & HIL" : "Docker Sandbox",
      subtitle: run.targetType === "esp32" ? "Flash Validation" : "Pytest Runner",
      icon: run.targetType === "esp32" ? Cpu : Terminal,
      status: isWaitingApproval ? "pending" : (isRunning ? "active" : (isSuccess ? "completed" : "failed")),
    },
    {
      id: "outcome",
      label: isSuccess ? "Success" : isRolledBack ? "Rolled Back" : isWaitingApproval ? "Paused" : "Failed",
      subtitle: isSuccess ? "All tests passing" : isRolledBack ? "Reverted" : isWaitingApproval ? "Awaiting Human" : "Halted",
      icon: isSuccess ? CheckCircle2 : isRolledBack ? RotateCcw : isWaitingApproval ? Clock : AlertCircle,
      status: isSuccess ? "completed" : isRolledBack ? "rolled_back" : isWaitingApproval ? "pending" : "failed",
    },
  ];

  return (
    <div className="p-5 border-b border-slate-800/80 bg-slate-900/30">
      <div className="flex items-center justify-between mb-4">
        <div>
          <span className="text-[11px] font-mono uppercase tracking-widest text-blue-400 font-semibold">
            State Machine Graph
          </span>
          <h3 className="text-sm font-semibold text-white mt-0.5">
            LangGraph Deterministic Flow
          </h3>
        </div>
        <div className="flex items-center gap-2">
          <span className="text-xs font-mono px-2.5 py-1 rounded-lg bg-slate-800 border border-slate-700 text-slate-300">
            Attempt {run.attempts} of {run.maxAttempts}
          </span>
        </div>
      </div>

      {/* Nodes visual track */}
      <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-2">
        {nodes.map((node) => {
          const Icon = node.icon;
          const isActive = node.status === "active";
          const isCompleted = node.status === "completed";
          const isWaiting = node.status === "waiting_approval";
          const isPending = node.status === "pending";
          const isNodeRolledBack = node.status === "rolled_back";
          const isNodeFailed = node.status === "failed";

          let borderStyle = "border-slate-800 bg-slate-900/40 text-slate-400";
          let iconStyle = "bg-slate-800 text-slate-400";

          if (isWaiting) {
            borderStyle = "border-amber-500/60 bg-amber-950/20 text-amber-300 shadow-md shadow-amber-500/10 ring-1 ring-amber-500/40 animate-pulse";
            iconStyle = "bg-amber-500 text-slate-950 font-bold";
          } else if (isPending) {
            borderStyle = "border-slate-800/60 bg-slate-900/20 text-slate-500 opacity-60";
            iconStyle = "bg-slate-800/60 text-slate-600";
          } else if (isActive) {
            borderStyle = "border-blue-500/60 bg-blue-950/20 text-blue-300 shadow-md shadow-blue-500/10 ring-1 ring-blue-500/40 animate-pulse";
            iconStyle = "bg-blue-500 text-white animate-bounce";
          } else if (isCompleted) {
            borderStyle = "border-emerald-500/30 bg-emerald-950/10 text-emerald-300";
            iconStyle = "bg-emerald-500/20 text-emerald-400 border border-emerald-500/30";
          } else if (isNodeRolledBack) {
            borderStyle = "border-rose-500/30 bg-rose-950/10 text-rose-300";
            iconStyle = "bg-rose-500/20 text-rose-400 border border-rose-500/30";
          } else if (isNodeFailed) {
            borderStyle = "border-red-500/30 bg-red-950/10 text-red-300";
            iconStyle = "bg-red-500/20 text-red-400 border border-red-500/30";
          }

          return (
            <div
              key={node.id}
              className={`p-3 rounded-xl border flex items-center gap-3 relative transition-all duration-200 ${borderStyle}`}
            >
              <div className={`w-8 h-8 rounded-lg flex items-center justify-center shrink-0 ${iconStyle}`}>
                <Icon className="w-4 h-4" />
              </div>
              <div className="overflow-hidden">
                <div className="text-xs font-semibold truncate text-slate-100">{node.label}</div>
                <div className="text-[10px] font-mono text-slate-400 truncate">{node.subtitle}</div>
              </div>
            </div>
          );
        })}
      </div>

      {/* Dynamic Multi-Agent Fleet Hierarchy Panel */}
      {((run as any).subagents || /media|image|asset|frontend|multi-agent/i.test(run.taskDescription)) && (
        <div className="mt-4 p-3.5 rounded-xl bg-slate-950/60 border border-blue-500/20 backdrop-blur">
          <div className="flex items-center justify-between mb-2.5">
            <div className="flex items-center gap-2">
              <span className="flex h-2 w-2 relative">
                <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-blue-400 opacity-75"></span>
                <span className="relative inline-flex rounded-full h-2 w-2 bg-blue-500"></span>
              </span>
              <span className="text-[11px] font-mono font-semibold uppercase tracking-wider text-blue-400">
                Dynamic Sub-Agent Fleet Hierarchy
              </span>
            </div>
            <span className="text-[10px] font-mono bg-blue-500/10 text-blue-300 border border-blue-500/30 px-2 py-0.5 rounded-full">
              Multi-Agent Collaboration
            </span>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-2.5 items-center">
            {/* Supervisor Node */}
            <div className="p-2.5 rounded-lg bg-slate-900 border border-purple-500/30 text-xs">
              <div className="flex items-center gap-1.5 text-purple-300 font-semibold mb-1">
                <span>🧠</span>
                <span>Lead Supervisor</span>
              </div>
              <p className="text-[10.5px] text-slate-400">
                Decomposed task into specialized sub-agents with dependency handoff.
              </p>
            </div>

            {/* Subagent 1: Asset Specialist */}
            <div className="p-2.5 rounded-lg bg-slate-900 border border-blue-500/30 text-xs relative">
              <div className="flex items-center justify-between mb-1">
                <div className="flex items-center gap-1.5 text-blue-300 font-semibold">
                  <span>🎨</span>
                  <span>Asset Specialist</span>
                </div>
                <span className="text-[9px] font-mono bg-emerald-500/10 text-emerald-400 px-1.5 py-0.5 rounded">
                  Completed
                </span>
              </div>
              <p className="text-[10.5px] text-slate-400 mb-1">
                Resolved &amp; delivered verified visual media asset.
              </p>
              <div className="text-[9.5px] text-blue-400 font-mono truncate">
                📦 Artifact &rarr; Frontend Specialist
              </div>
            </div>

            {/* Subagent 2: Frontend Specialist */}
            <div className="p-2.5 rounded-lg bg-slate-900 border border-emerald-500/30 text-xs">
              <div className="flex items-center justify-between mb-1">
                <div className="flex items-center gap-1.5 text-emerald-300 font-semibold">
                  <span>💻</span>
                  <span>Frontend Specialist</span>
                </div>
                <span className="text-[9px] font-mono bg-emerald-500/10 text-emerald-400 px-1.5 py-0.5 rounded">
                  Completed
                </span>
              </div>
              <p className="text-[10.5px] text-slate-400 mb-1">
                Constructed responsive HTML layout embedding peer asset.
              </p>
              <div className="text-[9.5px] text-emerald-400 font-mono truncate">
                ✔ Assembled into unified git patch
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
