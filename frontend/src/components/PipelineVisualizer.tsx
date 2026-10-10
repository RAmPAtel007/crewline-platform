"use client";

import { RunItem } from "./RunList";
import { CheckCircle2, Code2, Cpu, FileSearch, Flame, Play, RotateCcw, ShieldCheck, Terminal, AlertCircle } from "lucide-react";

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

  const nodes = [
    {
      id: "planner",
      label: "Planner",
      subtitle: "Context & Tree-sitter AST",
      icon: FileSearch,
      status: "completed",
    },
    {
      id: "coder",
      label: "Coder Agent",
      subtitle: "Gemini Unified Diff",
      icon: Code2,
      status: isRunning ? "active" : "completed",
    },
    {
      id: "tester",
      label: run.targetType === "esp32" ? "PlatformIO & HIL" : "Docker Pytest Sandbox",
      subtitle: run.targetType === "esp32" ? "USB Flash & Serial Validation" : "Pytest Isolation Runner",
      icon: run.targetType === "esp32" ? Cpu : Terminal,
      status: isRunning ? "active" : (isSuccess ? "completed" : "failed"),
    },
    {
      id: "outcome",
      label: isSuccess ? "Success (Merged)" : isRolledBack ? "Rolled Back" : "Failed",
      subtitle: isSuccess ? "All tests passing" : isRolledBack ? "Max attempts exceeded" : "Execution halted",
      icon: isSuccess ? CheckCircle2 : isRolledBack ? RotateCcw : AlertCircle,
      status: isSuccess ? "completed" : isRolledBack ? "rolled_back" : "failed",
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
      <div className="grid grid-cols-1 sm:grid-cols-4 gap-3">
        {nodes.map((node, idx) => {
          const Icon = node.icon;
          const isActive = node.status === "active";
          const isCompleted = node.status === "completed";
          const isNodeRolledBack = node.status === "rolled_back";
          const isNodeFailed = node.status === "failed";

          let borderStyle = "border-slate-800 bg-slate-900/40 text-slate-400";
          let iconStyle = "bg-slate-800 text-slate-400";

          if (isActive) {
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
    </div>
  );
}
