"use client";

import { CheckCircle2, Clock, Cpu, RotateCcw, AlertTriangle, PlayCircle, ShieldAlert } from "lucide-react";

export interface RunItem {
  _id: string;
  taskDescription: string;
  repoUrl: string;
  targetType: "software" | "esp32";
  status: "PENDING" | "RUNNING" | "SUCCESS" | "FAILED" | "ROLLED_BACK" | "WAITING_APPROVAL";
  attempts: number;
  maxAttempts: number;
  createdAt: string;
  completedAt?: string;
  appliedPatch?: string;
  testOutput?: string;
  errorMessage?: string;
}

interface RunListProps {
  runs: RunItem[];
  selectedRunId: string | null;
  onSelectRun: (id: string) => void;
}

export function RunList({ runs, selectedRunId, onSelectRun }: RunListProps) {
  const getStatusBadge = (status: RunItem["status"]) => {
    switch (status) {
      case "SUCCESS":
        return (
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
            <CheckCircle2 className="w-3 h-3" />
            Success
          </span>
        );
      case "RUNNING":
        return (
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold bg-blue-500/10 text-blue-400 border border-blue-500/20 animate-pulse">
            <PlayCircle className="w-3 h-3" />
            Running
          </span>
        );
      case "ROLLED_BACK":
        return (
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold bg-rose-500/10 text-rose-400 border border-rose-500/20">
            <RotateCcw className="w-3 h-3" />
            Rolled Back
          </span>
        );
      case "WAITING_APPROVAL":
        return (
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold bg-amber-500/10 text-amber-400 border border-amber-500/20">
            <ShieldAlert className="w-3 h-3" />
            Approval Req.
          </span>
        );
      case "FAILED":
      default:
        return (
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold bg-red-500/10 text-red-400 border border-red-500/20">
            <AlertTriangle className="w-3 h-3" />
            Failed
          </span>
        );
    }
  };

  const formatTime = (iso: string) => {
    try {
      const d = new Date(iso);
      return d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
    } catch {
      return iso;
    }
  };

  return (
    <div className="h-full flex flex-col bg-slate-950/60 border-r border-slate-800/80">
      {/* Header */}
      <div className="p-4 border-b border-slate-800/80 flex items-center justify-between">
        <h2 className="text-xs font-bold uppercase tracking-wider text-slate-400 font-mono">
          Task Execution Feed
        </h2>
        <span className="text-[11px] font-mono px-2 py-0.5 rounded bg-slate-800 text-slate-300">
          {runs.length} Runs
        </span>
      </div>

      {/* List */}
      <div className="flex-1 overflow-y-auto p-3 space-y-2">
        {runs.length === 0 ? (
          <div className="p-8 text-center text-slate-500 text-xs font-mono">
            No runs recorded yet. Click &quot;Launch Autonomous Run&quot; above to start your first task!
          </div>
        ) : (
          runs.map((run) => {
            const isSelected = run._id === selectedRunId;
            return (
              <div
                key={run._id}
                onClick={() => onSelectRun(run._id)}
                className={`p-3.5 rounded-xl border transition-all duration-150 cursor-pointer text-left ${
                  isSelected
                    ? "bg-slate-900/90 border-blue-500/50 shadow-md shadow-blue-500/10 ring-1 ring-blue-500/30"
                    : "bg-slate-900/40 border-slate-800/60 hover:bg-slate-900/70 hover:border-slate-700/80"
                }`}
              >
                {/* Status + Target Badge */}
                <div className="flex items-center justify-between gap-2 mb-2">
                  <div className="flex items-center gap-1.5">
                    {getStatusBadge(run.status)}
                    {run.targetType === "esp32" && (
                      <span className="inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded text-[10px] font-mono bg-amber-500/10 text-amber-300 border border-amber-500/20">
                        <Cpu className="w-2.5 h-2.5" /> ESP32
                      </span>
                    )}
                  </div>
                  <span className="text-[11px] font-mono text-slate-500 flex items-center gap-1">
                    <Clock className="w-3 h-3" />
                    {formatTime(run.createdAt)}
                  </span>
                </div>

                {/* Prompt preview */}
                <p className="text-xs text-slate-200 font-medium line-clamp-2 leading-relaxed">
                  {run.taskDescription}
                </p>

                {/* Target Repo path snippet */}
                <div className="mt-2.5 pt-2 border-t border-slate-800/60 flex items-center justify-between text-[11px] font-mono text-slate-500">
                  <span className="truncate max-w-[170px]">{run.repoUrl}</span>
                  <span>
                    Attempt {run.attempts}/{run.maxAttempts}
                  </span>
                </div>
              </div>
            );
          })
        )}
      </div>
    </div>
  );
}
