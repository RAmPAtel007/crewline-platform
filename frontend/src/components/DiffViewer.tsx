"use client";

import { useState } from "react";
import { Check, Copy, FileCode2, Terminal } from "lucide-react";

interface DiffViewerProps {
  patch: string | undefined;
}

export function DiffViewer({ patch }: DiffViewerProps) {
  const [copied, setCopied] = useState(false);

  if (!patch || !patch.trim()) {
    return (
      <div className="h-full flex flex-col items-center justify-center p-8 text-center text-slate-500 font-mono text-xs">
        <FileCode2 className="w-8 h-8 mb-2 opacity-40" />
        <p>No git patch generated for this task yet.</p>
      </div>
    );
  }

  const handleCopy = () => {
    navigator.clipboard.writeText(patch);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const lines = patch.split("\n");

  return (
    <div className="h-full flex flex-col bg-slate-950 font-mono text-xs">
      {/* Header bar */}
      <div className="px-4 py-2.5 bg-slate-900/80 border-b border-slate-800 flex items-center justify-between">
        <div className="flex items-center gap-2 text-slate-300">
          <Terminal className="w-3.5 h-3.5 text-blue-400" />
          <span className="font-semibold text-xs">Applied Unified Git Patch</span>
          <span className="text-[11px] text-slate-500">({lines.length} lines)</span>
        </div>
        <button
          onClick={handleCopy}
          className="flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-slate-800 hover:bg-slate-700 text-slate-300 text-xs transition-colors cursor-pointer border border-slate-700/60"
        >
          {copied ? (
            <>
              <Check className="w-3 h-3 text-emerald-400" />
              <span className="text-emerald-400">Copied</span>
            </>
          ) : (
            <>
              <Copy className="w-3 h-3" />
              <span>Copy Diff</span>
            </>
          )}
        </button>
      </div>

      {/* Code diff container */}
      <div className="flex-1 overflow-auto p-4 leading-relaxed font-mono">
        {lines.map((line, idx) => {
          let lineClass = "text-slate-300";
          let bgClass = "";

          if (line.startsWith("+") && !line.startsWith("+++")) {
            lineClass = "text-emerald-300";
            bgClass = "bg-emerald-950/40";
          } else if (line.startsWith("-") && !line.startsWith("---")) {
            lineClass = "text-rose-300";
            bgClass = "bg-rose-950/40";
          } else if (line.startsWith("@@")) {
            lineClass = "text-cyan-400 font-semibold";
            bgClass = "bg-cyan-950/20";
          } else if (line.startsWith("diff --git") || line.startsWith("---") || line.startsWith("+++")) {
            lineClass = "text-blue-400 font-bold";
          }

          return (
            <div key={idx} className={`flex px-2 py-0.5 rounded-sm ${bgClass}`}>
              <span className="w-8 select-none text-slate-600 text-right pr-3 shrink-0 text-[11px]">
                {idx + 1}
              </span>
              <span className={`whitespace-pre font-mono ${lineClass}`}>{line}</span>
            </div>
          );
        })}
      </div>
    </div>
  );
}
