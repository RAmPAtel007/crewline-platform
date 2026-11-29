"use client";

import { CheckCircle2, Clock, Cpu, RotateCcw, AlertTriangle, PlayCircle, ShieldAlert } from "lucide-react";

export interface RunItem {
  _id: string;
  taskDescription: string;
  repoUrl: string;
  targetType: "software" | "esp32";
  status: "PENDING" | "RUNNING" | "SUCCESS" | "FAILED" | "ROLLED_BACK" | "WAITING_APPROVAL" | "CANCELLED";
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
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200">
            <CheckCircle2 className="w-3 h-3" />
            Passed
          </span>
        );
      case "RUNNING":
        return (
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-semibold bg-blue-50 text-blue-700 border border-blue-200 animate-pulse">
            <PlayCircle className="w-3 h-3" />
            Running
          </span>
        );
      case "ROLLED_BACK":
        return (
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-semibold bg-rose-50 text-rose-700 border border-rose-200">
            <RotateCcw className="w-3 h-3" />
            Rolled Back
          </span>
        );
      case "WAITING_APPROVAL":
        return (
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold bg-amber-50 text-amber-700 border border-amber-300 animate-pulse">
            <ShieldAlert className="w-3 h-3" />
            Action Req.
          </span>
        );
      // Queued and stopped runs are not failures; they used to fall through to "Failed".
      case "PENDING":
        return (
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-semibold bg-sky-50 text-sky-700 border border-sky-200">
            <PlayCircle className="w-3 h-3" />
            Queued
          </span>
        );
      case "CANCELLED":
        return (
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-semibold bg-slate-100 text-slate-600 border border-slate-200">
            <RotateCcw className="w-3 h-3" />
            Stopped
          </span>
        );
      case "FAILED":
      default:
        return (
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-semibold bg-red-50 text-red-700 border border-red-200">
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
    <div className="h-full flex flex-col bg-white">
      {/* List */}
      <div className="flex-1 overflow-y-auto p-3 space-y-2.5">
        {runs.length === 0 ? (
          <div className="p-8 text-center text-slate-400 text-xs font-mono">
            No runs recorded yet. Start your first task!
          </div>
        ) : (
          runs.map((run) => {
            const isSelected = run._id === selectedRunId;
            return (
              <div
                key={run._id}
                onClick={() => onSelectRun(run._id)}
                className={`p-3.5 rounded-2xl border transition-all duration-150 cursor-pointer text-left ${
                  isSelected
                    ? "bg-blue-50/70 border-blue-400 shadow-sm ring-1 ring-blue-300"
                    : "bg-white border-slate-200 hover:bg-slate-50 hover:border-slate-300 shadow-xs"
                }`}
              >
                {/* Status + Target Badge */}
                <div className="flex items-center justify-between gap-2 mb-2">
                  <div className="flex items-center gap-1.5">
                    {getStatusBadge(run.status)}
                    {run.targetType === "esp32" && (
                      <span className="inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded text-[10px] font-mono bg-amber-50 text-amber-700 border border-amber-200">
                        <Cpu className="w-2.5 h-2.5" /> ESP32
                      </span>
                    )}
                  </div>
                  <span className="text-[10px] font-mono text-slate-400 flex items-center gap-1">
                    <Clock className="w-3 h-3" />
                    {formatTime(run.createdAt)}
                  </span>
                </div>

                {/* Prompt preview */}
                <p className="text-xs text-slate-800 font-medium line-clamp-2 leading-relaxed">
                  {run.taskDescription}
                </p>

                {/* Target Repo path snippet */}
                <div className="mt-2.5 pt-2 border-t border-slate-100 flex items-center justify-between text-[10.5px] font-mono text-slate-400">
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
