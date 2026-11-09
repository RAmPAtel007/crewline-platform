"use client";

import React from "react";
import { RotateCcw, AlertTriangle, X, Check, Loader2, GitCommit, Trash2, FolderCode } from "lucide-react";

interface RevertConfirmationModalProps {
  isOpen: boolean;
  onClose: () => void;
  onConfirm: () => void;
  isReverting: boolean;
  targetTurn: number;
  taskTitle: string;
  totalTurns: number;
  repoPath: string;
  commitSha?: string;
}

export function RevertConfirmationModal({
  isOpen,
  onClose,
  onConfirm,
  isReverting,
  targetTurn,
  taskTitle,
  totalTurns,
  repoPath,
  commitSha,
}: RevertConfirmationModalProps) {
  if (!isOpen) return null;

  const turnsToPruneCount = Math.max(0, totalTurns - targetTurn);

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-950/65 backdrop-blur-md animate-in fade-in duration-200">
      <div
        className="w-full max-w-lg bg-white/95 backdrop-blur-md rounded-2xl shadow-2xl border border-slate-200/90 overflow-hidden animate-in zoom-in-95 duration-200 ring-1 ring-black/10"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Modal Header */}
        <div className="px-6 py-4 bg-gradient-to-r from-amber-50 to-orange-50 border-b border-amber-200/80 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="w-9 h-9 rounded-xl bg-amber-500 text-white flex items-center justify-center shadow-sm">
              <RotateCcw className="w-5 h-5" />
            </div>
            <div>
              <h3 className="text-sm font-bold text-slate-900 leading-tight">
                Revert to Turn {targetTurn}
              </h3>
              <p className="text-xs text-amber-900/80 font-medium truncate max-w-xs sm:max-w-sm">
                {taskTitle}
              </p>
            </div>
          </div>
          <button
            onClick={onClose}
            disabled={isReverting}
            className="p-1 rounded-lg hover:bg-amber-200/50 text-slate-400 hover:text-slate-700 transition-colors cursor-pointer disabled:opacity-50"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Modal Body */}
        <div className="p-6 space-y-4 text-xs text-slate-600">
          <div className="p-3.5 rounded-xl bg-amber-50/70 border border-amber-200 flex items-start gap-3">
            <AlertTriangle className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
            <div className="space-y-1">
              <p className="font-semibold text-amber-950">
                What will this revert do?
              </p>
              <p className="text-amber-900/90 leading-relaxed">
                This action will roll back both your local disk files and the agent canvas to the exact moment Turn {targetTurn} completed.
              </p>
            </div>
          </div>

          {/* Details Checklist */}
          <div className="space-y-2.5 bg-slate-50 p-4 rounded-xl border border-slate-200/80">
            <div className="flex items-start gap-2.5">
              <FolderCode className="w-4 h-4 text-blue-600 shrink-0 mt-0.5" />
              <div>
                <span className="font-semibold text-slate-800">Local Files & Git Changes:</span>
                <p className="text-[11.5px] text-slate-500 mt-0.5">
                  All file modifications, insertions, and new files introduced in subsequent turns will be undone on your local drive at <span className="font-mono text-slate-700">{repoPath}</span>.
                </p>
              </div>
            </div>

            {turnsToPruneCount > 0 && (
              <div className="flex items-start gap-2.5">
                <Trash2 className="w-4 h-4 text-rose-500 shrink-0 mt-0.5" />
                <div>
                  <span className="font-semibold text-slate-800">Sequential Canvas Pruning:</span>
                  <p className="text-[11.5px] text-slate-500 mt-0.5">
                    {turnsToPruneCount} subsequent task group{turnsToPruneCount > 1 ? "s" : ""} (Turns {targetTurn + 1} to {totalTurns}) will be deleted one-by-one from the workflow.
                  </p>
                </div>
              </div>
            )}

            <div className="flex items-start gap-2.5">
              <GitCommit className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />
              <div>
                <span className="font-semibold text-slate-800">Continuous Workspace Sync:</span>
                <p className="text-[11.5px] text-slate-500 mt-0.5">
                  Conversation memory and session state will be rewound. You can immediately continue entering new prompts from this snapshot.
                </p>
              </div>
            </div>
          </div>

          {commitSha && (
            <div className="flex items-center justify-between px-3 py-2 rounded-lg bg-slate-100 text-[11px] font-mono text-slate-600 border border-slate-200">
              <span className="text-slate-400">Target Git Snapshot:</span>
              <span className="font-semibold text-slate-800">{commitSha.slice(0, 10)}</span>
            </div>
          )}
        </div>

        {/* Modal Footer Actions */}
        <div className="px-6 py-4 bg-slate-50 border-t border-slate-200 flex items-center justify-end gap-2.5">
          <button
            onClick={onClose}
            disabled={isReverting}
            className="px-4 py-2 rounded-xl border border-slate-200 bg-white hover:bg-slate-100 text-slate-700 font-semibold text-xs transition-colors cursor-pointer disabled:opacity-50"
          >
            Cancel
          </button>
          <button
            onClick={onConfirm}
            disabled={isReverting}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-amber-600 hover:bg-amber-700 text-white font-semibold text-xs shadow-sm shadow-amber-600/20 transition-all cursor-pointer disabled:opacity-50"
          >
            {isReverting ? (
              <>
                <Loader2 className="w-3.5 h-3.5 animate-spin" />
                <span>Reverting Local Files & Turns...</span>
              </>
            ) : (
              <>
                <RotateCcw className="w-3.5 h-3.5" />
                <span>Confirm Revert to Turn {targetTurn}</span>
              </>
            )}
          </button>
        </div>
      </div>
    </div>
  );
}

