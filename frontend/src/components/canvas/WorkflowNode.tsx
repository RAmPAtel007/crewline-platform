"use client";

import React from "react";
import { CanvasNodeData } from "./types";
import {
  FolderTree,
  Brain,
  Bot,
  Code2,
  ShieldCheck,
  ShieldAlert,
  Terminal,
  CheckCircle2,
  XCircle,
  Clock,
  RotateCcw,
  Sparkles,
  ChevronRight,
  Loader2,
  Layers,
  MessageSquareCode,
  GitMerge,
  ShieldX,
  Globe,
  Ban,
} from "lucide-react";

interface WorkflowNodeProps {
  node: CanvasNodeData;
  isSelected: boolean;
  onSelect: (nodeId: string) => void;
  style?: React.CSSProperties;
}

const ICON_MAP: Record<string, React.ElementType> = {
  FolderTree,
  Brain,
  Bot,
  Code2,
  ShieldCheck,
  ShieldAlert,
  Terminal,
  CheckCircle2,
  XCircle,
  Clock,
  RotateCcw,
  Sparkles,
  Layers,
  MessageSquareCode,
  GitMerge,
  ShieldX,
  Globe,
  Ban,
};

const COLOR_MAP = {
  cyan: {
    bg: "bg-cyan-50",
    border: "border-cyan-200",
    text: "text-cyan-700",
    iconBg: "bg-cyan-600 text-white",
    badge: "bg-cyan-100 text-cyan-800",
  },
  purple: {
    bg: "bg-purple-50",
    border: "border-purple-200",
    text: "text-purple-700",
    iconBg: "bg-purple-600 text-white",
    badge: "bg-purple-100 text-purple-800",
  },
  indigo: {
    bg: "bg-indigo-50",
    border: "border-indigo-200",
    text: "text-indigo-700",
    iconBg: "bg-indigo-600 text-white",
    badge: "bg-indigo-100 text-indigo-800",
  },
  amber: {
    bg: "bg-amber-50",
    border: "border-amber-200",
    text: "text-amber-700",
    iconBg: "bg-amber-500 text-white",
    badge: "bg-amber-100 text-amber-800",
  },
  blue: {
    bg: "bg-blue-50",
    border: "border-blue-200",
    text: "text-blue-700",
    iconBg: "bg-blue-600 text-white",
    badge: "bg-blue-100 text-blue-800",
  },
  emerald: {
    bg: "bg-emerald-50",
    border: "border-emerald-200",
    text: "text-emerald-700",
    iconBg: "bg-emerald-600 text-white",
    badge: "bg-emerald-100 text-emerald-800",
  },
  rose: {
    bg: "bg-rose-50",
    border: "border-rose-200",
    text: "text-rose-700",
    iconBg: "bg-rose-600 text-white",
    badge: "bg-rose-100 text-rose-800",
  },
  slate: {
    bg: "bg-slate-50",
    border: "border-slate-200",
    text: "text-slate-700",
    iconBg: "bg-slate-600 text-white",
    badge: "bg-slate-100 text-slate-800",
  },
  violet: {
    bg: "bg-violet-50",
    border: "border-violet-200",
    text: "text-violet-700",
    iconBg: "bg-violet-600 text-white",
    badge: "bg-violet-100 text-violet-800",
  },
};

export function WorkflowNode({ node, isSelected, onSelect, style }: WorkflowNodeProps) {
  const Icon = ICON_MAP[node.iconName] || Bot;
  const colors = COLOR_MAP[node.colorScheme] || COLOR_MAP.slate;

  const isRunning = node.status === "running";
  const isCompleted = node.status === "completed";
  const isWaiting = node.status === "waiting_approval";
  const isFailed = node.status === "failed";
  const isPending = node.status === "idle";

  // Outline and Shadow logic
  let borderClass = "border-slate-200/90";
  let shadowClass = "n8n-node-shadow";

  if (isWaiting) {
    borderClass = "border-amber-400 ring-2 ring-amber-300";
    shadowClass = "n8n-node-shadow-amber animate-pulse";
  } else if (isRunning) {
    borderClass = "border-blue-500 ring-2 ring-blue-300";
    shadowClass = "n8n-node-shadow-active";
  } else if (isSelected) {
    borderClass = "border-blue-600 ring-2 ring-blue-500";
    shadowClass = "shadow-md";
  } else if (isCompleted) {
    borderClass = "border-emerald-200";
  }

  return (
    <div
      onClick={() => onSelect(node.id)}
      style={style}
      className={`relative w-[280px] bg-white/90 backdrop-blur-md rounded-2xl border ${borderClass} ${shadowClass} transition-all duration-200 hover:-translate-y-0.5 hover:shadow-md cursor-pointer select-none group text-left animate-node-pop`}
    >
      {/* Top Input Port (Handle) */}
      <div className="absolute -top-2 left-1/2 -translate-x-1/2 w-4 h-4 rounded-full bg-white border-2 border-slate-300 group-hover:border-blue-500 flex items-center justify-center transition-colors">
        <div className="w-1.5 h-1.5 rounded-full bg-slate-400 group-hover:bg-blue-500" />
      </div>

      {/* Left Cross-Turn Input Port */}
      <div className="absolute -left-2 top-1/2 -translate-y-1/2 w-3.5 h-3.5 rounded-full bg-white border-2 border-slate-300 group-hover:border-blue-500 flex items-center justify-center transition-colors">
        <div className="w-1.5 h-1.5 rounded-full bg-slate-400 group-hover:bg-blue-500" />
      </div>

      {/* Right Cross-Turn Output Port */}
      <div className="absolute -right-2 top-1/2 -translate-y-1/2 w-3.5 h-3.5 rounded-full bg-white border-2 border-slate-300 group-hover:border-blue-500 flex items-center justify-center transition-colors">
        <div className="w-1.5 h-1.5 rounded-full bg-slate-400 group-hover:bg-blue-500" />
      </div>

      {/* Card Header & Content */}
      <div className="p-3.5">
        <div className="flex items-center justify-between gap-2.5 mb-2.5">
          {/* Icon Pill + Title */}
          <div className="flex items-center gap-2.5 min-w-0">
            <div className={`w-8 h-8 rounded-xl ${colors.iconBg} flex items-center justify-center shrink-0 shadow-sm`}>
              <Icon className="w-4 h-4" />
            </div>
            <div className="min-w-0">
              <h4 className="text-xs font-semibold text-slate-800 truncate leading-snug">
                {node.title}
              </h4>
              <p className="text-[10.5px] font-medium text-slate-400 truncate">
                {node.subtitle}
              </p>
            </div>
          </div>

          {/* Status Badge */}
          <div className="shrink-0">
            {isRunning && (
              <span className="flex items-center gap-1 px-2 py-0.5 rounded-full bg-blue-50 text-blue-600 text-[10px] font-semibold border border-blue-200">
                <Loader2 className="w-3 h-3 animate-spin" />
                Live
              </span>
            )}
            {isCompleted && (
              <span className="flex items-center gap-1 px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-600 text-[10px] font-semibold border border-emerald-200">
                <CheckCircle2 className="w-3 h-3" />
                Done
              </span>
            )}
            {isWaiting && (
              <span className="flex items-center gap-1 px-2 py-0.5 rounded-full bg-amber-50 text-amber-700 text-[10px] font-bold border border-amber-300 animate-pulse">
                <Clock className="w-3 h-3" />
                Action
              </span>
            )}
            {isFailed && (
              <span className="flex items-center gap-1 px-2 py-0.5 rounded-full bg-rose-50 text-rose-600 text-[10px] font-semibold border border-rose-200">
                <XCircle className="w-3 h-3" />
                Failed
              </span>
            )}
            {isPending && (
              <span className="text-[10px] font-mono text-slate-400 px-1.5 py-0.5 rounded bg-slate-100">
                Queue
              </span>
            )}
          </div>
        </div>

        {/* Quick summary metrics inside card */}
        <div className="pt-2 border-t border-slate-100 flex items-center justify-between text-[10.5px]">
          <div className="truncate text-slate-600 font-mono">
            {node.metrics?.symbols !== undefined && (
              <span>{node.metrics.symbols} AST symbols &bull; {node.metrics.files} files</span>
            )}
            {node.metrics?.subagentsCount !== undefined && (
              <span className="text-purple-600 font-semibold">{node.metrics.subagentsCount} Sub-Agents Branched</span>
            )}
            {node.subagentRole && (
              <span className="truncate max-w-[210px] inline-flex items-center gap-1">
                {node.details?.artifacts?.api_key_status === "mock_mode_active" || node.subagentRole === "data_specialist" ? (
                  <span className="text-amber-700 font-semibold truncate">⚡ Mock Stream Active</span>
                ) : node.details?.artifacts?.filename ? (
                  <span className="text-emerald-700 font-semibold truncate">📄 {node.details.artifacts.filename}</span>
                ) : (
                  <span className="text-indigo-600 font-medium capitalize truncate">{node.subagentRole.replace(/_/g, " ")}</span>
                )}
              </span>
            )}
            {node.metrics?.patchApplied !== undefined && (
              <span className={node.metrics.patchApplied ? "text-emerald-600 font-semibold" : "text-rose-600 font-semibold"}>
                {node.metrics.patchApplied ? "✔ Diff Applied" : "✖ Patch Failed"}
              </span>
            )}
            {node.metrics?.testsPassed !== undefined && (
              <span className={node.metrics.testsPassed ? "text-emerald-600 font-semibold" : "text-rose-600 font-semibold"}>
                {node.metrics.testsPassed ? "✔ Pytest Passed" : "✖ Pytest Failed"}
              </span>
            )}
            {node.metrics?.riskReason && (
              <span className="text-amber-700 truncate max-w-[190px] block">
                {node.metrics.riskReason}
              </span>
            )}
            {node.metrics?.toolCalls !== undefined && (
              <span className="text-sky-700 font-semibold">{node.metrics.toolCalls} MCP tool call{node.metrics.toolCalls === 1 ? "" : "s"}</span>
            )}
            {!node.metrics && !node.subagentRole && (
              <span className="text-slate-400">Click to view inspector</span>
            )}
          </div>

          <ChevronRight className="w-3.5 h-3.5 text-slate-400 group-hover:text-blue-500 group-hover:translate-x-0.5 transition-all shrink-0 ml-1" />
        </div>
      </div>

      {/* Bottom Output Port (Handle) */}
      <div className="absolute -bottom-2 left-1/2 -translate-x-1/2 w-4 h-4 rounded-full bg-white border-2 border-slate-300 group-hover:border-blue-500 flex items-center justify-center transition-colors">
        <div className="w-1.5 h-1.5 rounded-full bg-slate-400 group-hover:bg-blue-500" />
      </div>
    </div>
  );
}
