"use client";

import { useEffect, useState } from "react";
import { ShieldAlert, CheckCircle2, XCircle, Loader2, AlertTriangle, GitBranch, Trash2, MessageSquareText, Send } from "lucide-react";
import type { RunItem } from "./RunList";

interface ApprovalBannerProps {
  run: RunItem;
}

export function ApprovalBanner({ run }: ApprovalBannerProps) {
  const [loadingAction, setLoadingAction] = useState<"approve" | "reject" | "revise" | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [branchChoice, setBranchChoice] = useState<"main" | "custom">("main");
  const [customBranch, setCustomBranch] = useState("feature/crewline-patch");
  const [showFeedback, setShowFeedback] = useState(false);
  const [feedback, setFeedback] = useState("");
  const [revisionSent, setRevisionSent] = useState(false);

  // A new gate message means the revised change is back for review: show the buttons again.
  useEffect(() => {
    setRevisionSent(false);
  }, [run.errorMessage]);

  if (run.status !== "WAITING_APPROVAL") {
    return null;
  }

  const errorLower = (run.errorMessage || "").toLowerCase();
  const descLower = (run.taskDescription || "").toLowerCase();

  // Review mode / revision pauses (not a risk finding)
  const isReviewPause = errorLower.startsWith("review requested") || /^revision \d+ is ready/.test(errorLower);
  const isPushApproval = errorLower.includes("push") || descLower.includes("push");
  const isDeleteApproval =
    errorLower.includes("delete") ||
    errorLower.includes("remove") ||
    errorLower.includes("wipe") ||
    descLower.includes("delete") ||
    descLower.includes("remove") ||
    descLower.includes("wipe");

  const isDeleteAll =
    errorLower.includes("all files") ||
    errorLower.includes("files and folders") ||
    descLower.includes("delete all") ||
    descLower.includes("all files and folders") ||
    descLower.includes("empty");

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

  // Human-in-the-loop revision: send the change back to the coder with feedback.
  const handleRequestChanges = async () => {
    const clean = feedback.trim();
    if (clean.length < 3) {
      setActionError("Describe what should change (at least a few words).");
      return;
    }
    setLoadingAction("revise");
    setActionError(null);
    const backendUrl = process.env.NEXT_PUBLIC_BACKEND_URL || "http://127.0.0.1:8000";
    try {
      const response = await fetch(`${backendUrl}/api/tasks/${run._id}/revise`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ feedback: clean }),
      });
      if (!response.ok) {
        const errorData = await response.json().catch(() => ({}));
        throw new Error(errorData.detail || "Could not send the change request");
      }
      setRevisionSent(true);
      setFeedback("");
      setShowFeedback(false);
    } catch (err: any) {
      setActionError(err.message || "Could not send the change request.");
    } finally {
      setLoadingAction(null);
    }
  };

  const colorConfig = isDeleteApproval
    ? {
        cardBg: "bg-rose-50/90 border-rose-200",
        iconWrap: "bg-rose-100 text-rose-600 border-rose-200",
        title: "text-rose-900",
        badge: "bg-rose-100/90 text-rose-700 border-rose-300",
        innerBox: "bg-white/80 border-rose-200/70 text-slate-800",
        borderDivider: "border-rose-200/80",
        btnApprove: "bg-rose-600 hover:bg-rose-700 text-white shadow-rose-600/20",
      }
    : isPushApproval
    ? {
        cardBg: "bg-indigo-50/90 border-indigo-200",
        iconWrap: "bg-indigo-100 text-indigo-600 border-indigo-200",
        title: "text-indigo-900",
        badge: "bg-indigo-100/90 text-indigo-700 border-indigo-300",
        innerBox: "bg-white/80 border-indigo-200/70 text-slate-800",
        borderDivider: "border-indigo-200/80",
        btnApprove: "bg-indigo-600 hover:bg-indigo-700 text-white shadow-indigo-600/20",
      }
    : {
        cardBg: "bg-amber-50/90 border-amber-200",
        iconWrap: "bg-amber-100 text-amber-600 border-amber-200",
        title: "text-amber-900",
        badge: "bg-amber-100/90 text-amber-700 border-amber-300",
        innerBox: "bg-white/80 border-amber-200/70 text-slate-800",
        borderDivider: "border-amber-200/80",
        btnApprove: "bg-emerald-600 hover:bg-emerald-700 text-white shadow-emerald-600/20",
      };

  return (
    <div className={`w-full rounded-2xl border p-4.5 shadow-sm transition-all ${colorConfig.cardBg}`}>
      <div className="flex flex-col gap-3">
        {/* Header: Icon + Title + Badge */}
        <div className="flex items-start gap-3">
          <div
            className={`w-9 h-9 rounded-xl border flex items-center justify-center shrink-0 shadow-2xs ${colorConfig.iconWrap}`}
          >
            {isDeleteApproval ? (
              <Trash2 className="w-4.5 h-4.5 animate-pulse" />
            ) : (
              <ShieldAlert className="w-4.5 h-4.5 animate-pulse" />
            )}
          </div>

          <div className="flex-1 min-w-0">
            <div className="flex items-center justify-between gap-2 flex-wrap">
              <span className={`text-xs font-bold uppercase tracking-wider ${colorConfig.title}`}>
                {isDeleteApproval
                  ? isDeleteAll
                    ? "Full Repository Wipe Request"
                    : "Destructive File Deletion Request"
                  : isPushApproval
                  ? "Remote Repository Push Confirmation"
                  : isReviewPause
                  ? "Review Before Applying"
                  : "Human-in-the-Loop Review Required"}
              </span>
              <span className={`px-2 py-0.5 rounded-md text-[10px] font-mono font-bold border ${colorConfig.badge}`}>
                {isDeleteApproval ? "Confirm Deletion" : isPushApproval ? "Push Gate" : isReviewPause ? "Review" : "High Risk"}
              </span>
            </div>

            {/* Content card with high contrast text */}
            <div className={`mt-2 p-3 rounded-xl border shadow-2xs leading-relaxed text-xs ${colorConfig.innerBox}`}>
              <p className="font-medium text-slate-800 break-words">
                {run.errorMessage ||
                  (isDeleteApproval
                    ? "Are you sure you want to delete these files? Human approval is required before permanently deleting."
                    : "The agent generated high-risk changes that require your approval before proceeding.")}
              </p>
            </div>
          </div>
        </div>

        {/* Dynamic Branch Selection for Remote Push */}
        {isPushApproval && (
          <div className={`pt-3 border-t ${colorConfig.borderDivider} flex flex-col gap-2`}>
            <span className="text-slate-700 font-semibold text-[11px] flex items-center gap-1.5">
              <GitBranch className="w-3.5 h-3.5 text-indigo-600" />
              Target Remote Branch:
            </span>
            <div className="flex flex-wrap items-center gap-2">
              <div className="inline-flex rounded-lg border border-slate-200 p-0.5 bg-white shadow-2xs">
                <button
                  type="button"
                  onClick={() => setBranchChoice("main")}
                  className={`px-2.5 py-1 rounded-md text-xs font-medium transition cursor-pointer ${
                    branchChoice === "main"
                      ? "bg-indigo-600 text-white font-semibold shadow-xs"
                      : "text-slate-600 hover:text-slate-900"
                  }`}
                >
                  main branch
                </button>
                <button
                  type="button"
                  onClick={() => setBranchChoice("custom")}
                  className={`px-2.5 py-1 rounded-md text-xs font-medium transition cursor-pointer ${
                    branchChoice === "custom"
                      ? "bg-indigo-600 text-white font-semibold shadow-xs"
                      : "text-slate-600 hover:text-slate-900"
                  }`}
                >
                  Custom Branch
                </button>
              </div>
              {branchChoice === "custom" && (
                <input
                  type="text"
                  value={customBranch}
                  onChange={(e) => setCustomBranch(e.target.value)}
                  placeholder="branch name (e.g. feature/my-patch)"
                  className="flex-1 min-w-[180px] px-2.5 py-1 rounded-lg bg-white border border-slate-200 text-xs text-slate-800 placeholder:text-slate-400 focus:outline-none focus:ring-1 focus:ring-indigo-500 shadow-2xs"
                />
              )}
            </div>
          </div>
        )}

        {/* Request changes: feedback goes back to the coder, the revision pauses here again */}
        {!isPushApproval && showFeedback && (
          <div className={`pt-3 border-t ${colorConfig.borderDivider} flex flex-col gap-2`}>
            <label htmlFor={`feedback-${run._id}`} className="text-slate-700 font-semibold text-[11px] flex items-center gap-1.5">
              <MessageSquareText className="w-3.5 h-3.5 text-indigo-600" />
              What should the coder change?
            </label>
            <textarea
              id={`feedback-${run._id}`}
              rows={3}
              value={feedback}
              onChange={(e) => setFeedback(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) handleRequestChanges();
              }}
              maxLength={4000}
              autoFocus
              placeholder="e.g. Keep the old function name and add a test for negative numbers."
              className="w-full resize-none rounded-lg border border-slate-200 bg-white px-2.5 py-2 text-base text-slate-800 shadow-2xs placeholder:text-slate-400 focus:outline-none focus:ring-1 focus:ring-indigo-500 sm:text-xs"
            />
            <div className="flex items-center justify-end gap-2">
              <button
                type="button"
                onClick={() => setShowFeedback(false)}
                className="px-3 py-1.5 rounded-lg text-xs font-medium text-slate-600 hover:bg-white/80 cursor-pointer"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleRequestChanges}
                disabled={loadingAction !== null || feedback.trim().length < 3}
                className="flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold shadow-sm transition cursor-pointer disabled:opacity-50"
              >
                {loadingAction === "revise" ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Send className="w-3.5 h-3.5" />}
                Send to coder
              </button>
            </div>
          </div>
        )}

        {revisionSent && (
          <div className="flex items-center gap-2 rounded-xl border border-indigo-200 bg-indigo-50 px-3 py-2 text-xs font-medium text-indigo-800">
            <Loader2 className="w-3.5 h-3.5 animate-spin" />
            Change request sent. The coder is revising; the new version will pause here for review.
          </div>
        )}

        {/* Action Buttons Row (hidden while a requested revision is in progress) */}
        <div className={`pt-2.5 border-t ${colorConfig.borderDivider} flex items-center justify-end gap-2.5 flex-wrap ${revisionSent ? "hidden" : ""}`}>
          {!isPushApproval && !showFeedback && !revisionSent && (
            <button
              type="button"
              onClick={() => setShowFeedback(true)}
              disabled={loadingAction !== null}
              className="mr-auto flex items-center gap-1.5 px-3.5 py-2 rounded-xl border border-indigo-200 bg-white hover:bg-indigo-50 text-indigo-700 text-xs font-semibold shadow-2xs transition cursor-pointer disabled:opacity-50"
            >
              <MessageSquareText className="w-3.5 h-3.5" />
              Request changes
            </button>
          )}
          <button
            onClick={() => handleResolve("reject")}
            disabled={loadingAction !== null}
            className="flex items-center gap-1.5 px-3.5 py-2 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 text-slate-700 text-xs font-semibold shadow-2xs hover:border-slate-300 transition cursor-pointer disabled:opacity-50"
          >
            {loadingAction === "reject" ? (
              <Loader2 className="w-3.5 h-3.5 animate-spin text-slate-500" />
            ) : (
              <XCircle className="w-3.5 h-3.5 text-slate-400" />
            )}
            <span>
              {isDeleteApproval
                ? isDeleteAll
                  ? "Cancel & Keep Files"
                  : "Cancel & Keep File"
                : isPushApproval
                ? "Cancel Push"
                : "Reject & Revert"}
            </span>
          </button>

          <button
            onClick={() => handleResolve("approve")}
            disabled={loadingAction !== null}
            className={`flex items-center gap-1.5 px-4 py-2 rounded-xl text-xs font-semibold shadow-sm hover:shadow transition cursor-pointer disabled:opacity-50 ${colorConfig.btnApprove}`}
          >
            {loadingAction === "approve" ? (
              <Loader2 className="w-3.5 h-3.5 animate-spin" />
            ) : (
              <CheckCircle2 className="w-3.5 h-3.5 text-white/90" />
            )}
            <span>
              {isDeleteApproval
                ? isDeleteAll
                  ? "Yes, Delete All"
                  : "Yes, Delete File"
                : isPushApproval
                ? `Approve & Push (${branchChoice === "custom" && customBranch.trim() ? customBranch.trim() : "main"})`
                : "Approve & Apply"}
            </span>
          </button>
        </div>
      </div>

      {actionError && (
        <div className="mt-3 flex items-start gap-2 text-xs text-rose-700 bg-rose-100/90 p-2.5 rounded-xl border border-rose-300 font-medium">
          <AlertTriangle className="w-4 h-4 text-rose-600 shrink-0 mt-0.5" />
          <span>{actionError}</span>
        </div>
      )}
    </div>
  );
}
