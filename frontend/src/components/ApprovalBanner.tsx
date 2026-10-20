"use client";

import { useState } from "react";
import { ShieldAlert, CheckCircle2, XCircle, Loader2, AlertTriangle, GitBranch, Trash2 } from "lucide-react";
import type { RunItem } from "./RunList";

interface ApprovalBannerProps {
  run: RunItem;
}

export function ApprovalBanner({ run }: ApprovalBannerProps) {
  const [loadingAction, setLoadingAction] = useState<"approve" | "reject" | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [branchChoice, setBranchChoice] = useState<"main" | "custom">("main");
  const [customBranch, setCustomBranch] = useState("feature/crewline-patch");

  if (run.status !== "WAITING_APPROVAL") {
    return null;
  }

  const isPushApproval = (run.errorMessage || "").toLowerCase().includes("push");
  const isDeleteApproval = (run.errorMessage || "").toLowerCase().includes("delete") || 
                           (run.errorMessage || "").toLowerCase().includes("remove") ||
                           (run.taskDescription || "").toLowerCase().includes("delete file") ||
                           (run.taskDescription || "").toLowerCase().includes("remove file");

  const handleResolve = async (action: "approve" | "reject") => {
    setLoadingAction(action);
    setActionError(null);

    const backendUrl = process.env.NEXT_PUBLIC_BACKEND_URL || "http://127.0.0.1:8000";

    const payload: { branch_name?: string } = {};
    if (action === "approve" && isPushApproval) {
      payload.branch_name = branchChoice === "custom" && customBranch.trim() ? customBranch.trim() : "main";
    }

    try {
      const response = await fetch(`${backendUrl}/api/tasks/${run._id}/${action}`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify(payload),
      });

      if (!response.ok) {
        const errorData = await response.json().catch(() => ({}));
        throw new Error(errorData.detail || `Failed to ${action} task`);
      }
    } catch (err: any) {
      console.error(`Approval error:`, err);
      setActionError(err.message || `An error occurred while attempting to ${action} task.`);
    } finally {
      setLoadingAction(null);
    }
  };

  return (
    <div className={`mx-5 my-4 p-4 rounded-xl border shadow-lg ${
      isDeleteApproval 
        ? "border-rose-500/40 bg-rose-950/20 shadow-rose-950/30"
        : isPushApproval
        ? "border-indigo-500/40 bg-indigo-950/20 shadow-indigo-950/30"
        : "border-amber-500/40 bg-amber-950/20 shadow-amber-950/30"
    }`}>
      <div className="flex flex-col gap-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div className="flex items-start gap-3">
            <div className={`w-9 h-9 rounded-lg border flex items-center justify-center shrink-0 ${
              isDeleteApproval
                ? "bg-rose-500/20 border-rose-500/30 text-rose-400"
                : isPushApproval
                ? "bg-indigo-500/20 border-indigo-500/30 text-indigo-400"
                : "bg-amber-500/20 border-amber-500/30 text-amber-400"
            }`}>
              {isDeleteApproval ? (
                <Trash2 className="w-5 h-5 animate-pulse text-rose-400" />
              ) : (
                <ShieldAlert className="w-5 h-5 animate-pulse" />
              )}
            </div>
            <div>
              <div className="flex items-center gap-2">
                <span className={`text-xs font-bold uppercase tracking-wider ${
                  isDeleteApproval ? "text-rose-400" : isPushApproval ? "text-indigo-400" : "text-amber-400"
                }`}>
                  {isDeleteApproval
                    ? "Destructive File Deletion Request"
                    : isPushApproval
                    ? "Remote Repository Push Confirmation"
                    : "Human-in-the-Loop Review Required"}
                </span>
                <span className={`px-1.5 py-0.5 rounded text-[10px] font-mono font-semibold border ${
                  isDeleteApproval
                    ? "bg-rose-500/20 text-rose-300 border-rose-500/30"
                    : isPushApproval
                    ? "bg-indigo-500/20 text-indigo-300 border-indigo-500/30"
                    : "bg-amber-500/20 text-amber-300 border-amber-500/30"
                }`}>
                  {isDeleteApproval ? "Confirm Deletion" : isPushApproval ? "Push Gate" : "High Risk"}
                </span>
              </div>
              <p className="text-xs text-slate-200 mt-1 font-mono leading-relaxed">
                {run.errorMessage || (
                  isDeleteApproval
                    ? "Are you sure you want to delete this file? User confirmation is required before proceeding."
                    : "The agent generated changes that require your confirmation before proceeding."
                )}
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2 shrink-0 self-end sm:self-center">
            <button
              onClick={() => handleResolve("reject")}
              disabled={loadingAction !== null}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-700 bg-slate-900/60 hover:bg-slate-800 text-slate-300 hover:text-white text-xs font-medium transition cursor-pointer disabled:opacity-50"
            >
              {loadingAction === "reject" ? (
                <Loader2 className="w-3.5 h-3.5 animate-spin" />
              ) : (
                <XCircle className="w-3.5 h-3.5 text-slate-400" />
              )}
              {isDeleteApproval ? "Cancel & Keep File" : isPushApproval ? "Cancel Push" : "Reject & Revert"}
            </button>

            <button
              onClick={() => handleResolve("approve")}
              disabled={loadingAction !== null}
              className={`flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-white text-xs font-semibold shadow-md transition cursor-pointer disabled:opacity-50 ${
                isDeleteApproval
                  ? "bg-rose-600 hover:bg-rose-500 shadow-rose-600/20"
                  : isPushApproval
                  ? "bg-indigo-600 hover:bg-indigo-500 shadow-indigo-600/20"
                  : "bg-emerald-600 hover:bg-emerald-500 shadow-emerald-600/20"
              }`}
            >
              {loadingAction === "approve" ? (
                <Loader2 className="w-3.5 h-3.5 animate-spin" />
              ) : (
                <CheckCircle2 className="w-3.5 h-3.5 text-white/90" />
              )}
              {isDeleteApproval
                ? "Yes, Delete File"
                : isPushApproval
                ? `Approve & Push to ${branchChoice === "custom" ? customBranch : "main"}`
                : "Approve & Apply"}
            </button>
          </div>
        </div>

        {/* Dynamic Branch Selection for Remote Push */}
        {isPushApproval && (
          <div className="pt-3 border-t border-indigo-500/20 flex flex-wrap items-center gap-3 text-xs">
            <span className="text-slate-400 font-mono flex items-center gap-1.5">
              <GitBranch className="w-3.5 h-3.5 text-indigo-400" />
              Select Target Branch:
            </span>
            <div className="flex items-center gap-2 bg-slate-950/60 p-1 rounded-lg border border-slate-800">
              <button
                type="button"
                onClick={() => setBranchChoice("main")}
                className={`px-2.5 py-1 rounded text-xs font-mono transition cursor-pointer ${
                  branchChoice === "main"
                    ? "bg-indigo-600 text-white font-semibold shadow-sm"
                    : "text-slate-400 hover:text-slate-200"
                }`}
              >
                main branch
              </button>
              <button
                type="button"
                onClick={() => setBranchChoice("custom")}
                className={`px-2.5 py-1 rounded text-xs font-mono transition cursor-pointer ${
                  branchChoice === "custom"
                    ? "bg-indigo-600 text-white font-semibold shadow-sm"
                    : "text-slate-400 hover:text-slate-200"
                }`}
              >
                Other / Feature Branch
              </button>
            </div>
            {branchChoice === "custom" && (
              <input
                type="text"
                value={customBranch}
                onChange={(e) => setCustomBranch(e.target.value)}
                placeholder="branch name (e.g. feature/my-patch)"
                className="px-2.5 py-1 rounded bg-slate-900 border border-indigo-500/40 text-xs font-mono text-indigo-200 focus:outline-none focus:ring-1 focus:ring-indigo-500"
              />
            )}
          </div>
        )}
      </div>

      {actionError && (
        <div className="mt-3 flex items-center gap-2 text-xs text-rose-400 bg-rose-950/40 p-2 rounded-lg border border-rose-500/20 font-mono">
          <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
          <span>{actionError}</span>
        </div>
      )}
    </div>
  );
}
