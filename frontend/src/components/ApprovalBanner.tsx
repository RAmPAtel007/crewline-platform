"use client";

import { useState } from "react";
import { ShieldAlert, CheckCircle2, XCircle, Loader2, AlertTriangle } from "lucide-react";
import { RunItem } from "./RunList";

interface ApprovalBannerProps {
  run: RunItem;
}

export function ApprovalBanner({ run }: ApprovalBannerProps) {
  const [loadingAction, setLoadingAction] = useState<"approve" | "reject" | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  if (run.status !== "WAITING_APPROVAL") {
    return null;
  }

  const handleResolve = async (action: "approve" | "reject") => {
    setLoadingAction(action);
    setActionError(null);

    const backendUrl = process.env.NEXT_PUBLIC_BACKEND_URL || "http://127.0.0.1:8000";

    try {
      const response = await fetch(`${backendUrl}/api/tasks/${run._id}/${action}`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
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
    <div className="mx-5 my-4 p-4 rounded-xl border border-amber-500/40 bg-amber-950/20 shadow-lg shadow-amber-950/30">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div className="flex items-start gap-3">
          <div className="w-9 h-9 rounded-lg bg-amber-500/20 border border-amber-500/30 flex items-center justify-center shrink-0 text-amber-400">
            <ShieldAlert className="w-5 h-5 animate-pulse" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <span className="text-xs font-bold uppercase tracking-wider text-amber-400">
                Human-in-the-Loop Review Required
              </span>
              <span className="px-1.5 py-0.5 rounded text-[10px] font-mono font-semibold bg-amber-500/20 text-amber-300 border border-amber-500/30">
                High Risk
              </span>
            </div>
            <p className="text-xs text-slate-200 mt-1 font-mono leading-relaxed">
              {run.errorMessage || "The agent generated changes that overwrite or delete files without explicit prompt instructions."}
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2 shrink-0 self-end sm:self-center">
          <button
            onClick={() => handleResolve("reject")}
            disabled={loadingAction !== null}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-rose-500/30 bg-rose-950/30 hover:bg-rose-900/40 text-rose-300 hover:text-white text-xs font-medium transition cursor-pointer disabled:opacity-50"
          >
            {loadingAction === "reject" ? (
              <Loader2 className="w-3.5 h-3.5 animate-spin" />
            ) : (
              <XCircle className="w-3.5 h-3.5 text-rose-400" />
            )}
            Reject & Revert
          </button>

          <button
            onClick={() => handleResolve("approve")}
            disabled={loadingAction !== null}
            className="flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-semibold shadow-md shadow-emerald-600/20 transition cursor-pointer disabled:opacity-50"
          >
            {loadingAction === "approve" ? (
              <Loader2 className="w-3.5 h-3.5 animate-spin" />
            ) : (
              <CheckCircle2 className="w-3.5 h-3.5 text-emerald-200" />
            )}
            Approve & Apply
          </button>
        </div>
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
