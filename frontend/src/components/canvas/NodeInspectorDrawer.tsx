"use client";

import React, { useState } from "react";
import { CanvasNodeData } from "./types";
import { DiffViewer } from "../DiffViewer";
import { ApprovalBanner } from "../ApprovalBanner";
import { NodeInsights } from "./NodeInsights";
import {
  X,
  FolderTree,
  Brain,
  Bot,
  Code2,
  ShieldCheck,
  ShieldAlert,
  Terminal,
  CheckCircle2,
  Clock,
  Layers,
  Sparkles,
  ExternalLink,
  FileCode,
  MessageSquareCode,
  GitMerge,
  ListChecks,
  Activity,
  FileText,
  Copy,
  Check,
  ArrowRight,
  CornerDownRight,
  AlertCircle,
  PlayCircle,
  ChevronRight,
  Globe,
} from "lucide-react";

interface NodeInspectorDrawerProps {
  node: CanvasNodeData | null;
  onClose: () => void;
  run?: any;
}

export function NodeInspectorDrawer({ node, onClose, run }: NodeInspectorDrawerProps) {
  const [activeTab, setActiveTab] = useState<"roadmap" | "artifacts" | "telemetry">("roadmap");
  const [copiedJson, setCopiedJson] = useState(false);

  if (!node) return null;

  const isCompleted = node.status === "completed";
  const isRunning = node.status === "running";
  const isWaitingApproval = node.status === "waiting_approval";
  const isIdle = node.status === "idle";
  const isFailed = node.status === "failed";

  const handleCopyJson = () => {
    const payload = {
      nodeId: node.id,
      nodeType: node.type,
      status: node.status,
      title: node.title,
      subtitle: node.subtitle,
      turnNumber: node.turnNumber,
      metrics: node.metrics,
      details: node.details,
      rawStep: node.rawStep,
    };
    navigator.clipboard.writeText(JSON.stringify(payload, null, 2));
    setCopiedJson(true);
    setTimeout(() => setCopiedJson(false), 2000);
  };

  const streamTitle = node.details?.stream_title;
  const depth = node.details?.depth;
  const dependsOn = node.details?.depends_on || [];
  const handedOffTo = node.details?.handed_off_to;

  return (
    <div className="fixed top-0 right-0 bottom-0 w-full sm:w-[540px] z-50 bg-white border-l border-slate-200 shadow-2xl flex flex-col animate-in slide-in-from-right duration-200 overflow-hidden text-slate-800 font-sans">
      {/* 1. Drawer Header */}
      <div className="px-5 py-4 border-b border-slate-200 flex items-center justify-between bg-slate-50/70">
        <div className="flex items-center gap-3 min-w-0">
          <div className="w-10 h-10 rounded-xl bg-blue-600 text-white flex items-center justify-center shrink-0 shadow-sm">
            {node.type === "prompt" && <MessageSquareCode className="w-5 h-5" />}
            {node.type === "guardrail" && <ShieldCheck className="w-5 h-5" />}
            {node.type === "research" && <Globe className="w-5 h-5" />}
            {node.type === "indexer" && <FolderTree className="w-5 h-5" />}
            {node.type === "supervisor" && <Brain className="w-5 h-5" />}
            {node.type === "subagent" && <Bot className="w-5 h-5" />}
            {node.type === "coder" && <Code2 className="w-5 h-5" />}
            {node.type === "reviewer" && <ShieldCheck className="w-5 h-5" />}
            {node.type === "approval" && <ShieldAlert className="w-5 h-5" />}
            {node.type === "tester" && <Terminal className="w-5 h-5" />}
            {node.type === "outcome" && <CheckCircle2 className="w-5 h-5" />}
            {node.type === "convergence" && <GitMerge className="w-5 h-5" />}
          </div>
          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <h3 className="text-sm font-bold text-slate-900 truncate">
                {node.title}
              </h3>
              {depth !== undefined && (
                <span className="px-1.5 py-0.5 rounded bg-indigo-50 border border-indigo-200 text-indigo-700 font-mono text-[10px] font-bold shrink-0">
                  Depth {depth}
                </span>
              )}
            </div>
            <p className="text-xs text-slate-500 truncate mt-0.5">
              {streamTitle ? `${streamTitle} • ` : ""}{node.subtitle}
            </p>
          </div>
        </div>

        <div className="flex items-center gap-1.5">
          <button
            onClick={handleCopyJson}
            className="p-1.5 rounded-lg hover:bg-slate-200/70 text-slate-500 hover:text-slate-800 transition-colors cursor-pointer"
            title="Copy Raw Node JSON payload"
          >
            {copiedJson ? <Check className="w-4 h-4 text-emerald-600" /> : <Copy className="w-4 h-4" />}
          </button>
          <button
            onClick={onClose}
            className="p-1.5 rounded-lg hover:bg-slate-200/70 text-slate-400 hover:text-slate-700 transition-colors cursor-pointer"
            title="Close Drawer (Esc)"
          >
            <X className="w-5 h-5" />
          </button>
        </div>
      </div>

      {/* 2. Real-Time Status & Lifecycle Banner */}
      <div className="px-5 py-3 border-b border-slate-200 bg-white flex items-center justify-between text-xs">
        <div className="flex items-center gap-2">
          <span
            className={`w-2.5 h-2.5 rounded-full ${isCompleted
                ? "bg-emerald-500"
                : isRunning
                  ? "bg-blue-500 animate-pulse"
                  : isWaitingApproval
                    ? "bg-amber-500 animate-pulse"
                    : isFailed
                      ? "bg-rose-500"
                      : "bg-slate-300"
              }`}
          />
          <span className="font-bold uppercase tracking-wider text-[11px] text-slate-700">
            {isRunning ? "Executing Now" : isCompleted ? "Execution Completed" : isWaitingApproval ? "Waiting Human Approval" : isFailed ? "Execution Failed" : "Queued in Pipeline"}
          </span>
        </div>

        <div className="flex items-center gap-3 text-slate-500 font-mono text-[11px]">
          <span>Turn {node.turnNumber || 1}</span>
          {node.rawStep?.timestamp && (
            <span>{new Date(node.rawStep.timestamp).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" })}</span>
          )}
        </div>
      </div>

      {/* 3. Developer Navigation Tabs */}
      <div className="px-5 border-b border-slate-200 bg-slate-50/50 flex gap-6 text-xs font-semibold">
        <button
          onClick={() => setActiveTab("roadmap")}
          className={`py-2.5 flex items-center gap-1.5 border-b-2 transition-colors cursor-pointer ${activeTab === "roadmap"
              ? "border-blue-600 text-blue-600"
              : "border-transparent text-slate-500 hover:text-slate-800"
            }`}
        >
          <ListChecks className="w-3.5 h-3.5" />
          Roadmap & Plan
        </button>
        <button
          onClick={() => setActiveTab("artifacts")}
          className={`py-2.5 flex items-center gap-1.5 border-b-2 transition-colors cursor-pointer ${activeTab === "artifacts"
              ? "border-blue-600 text-blue-600"
              : "border-transparent text-slate-500 hover:text-slate-800"
            }`}
        >
          <FileCode className="w-3.5 h-3.5" />
          Code & Artifacts
        </button>
        <button
          onClick={() => setActiveTab("telemetry")}
          className={`py-2.5 flex items-center gap-1.5 border-b-2 transition-colors cursor-pointer ${activeTab === "telemetry"
              ? "border-blue-600 text-blue-600"
              : "border-transparent text-slate-500 hover:text-slate-800"
            }`}
        >
          <Activity className="w-3.5 h-3.5" />
          Telemetry & Logs
        </button>
      </div>

      {/* 4. Tab Contents */}
      <div className="flex-1 overflow-y-auto p-5 space-y-5 text-xs">
        {/* ======================================================== */}
        {/* TAB 1: ROADMAP & EXECUTION PLAN                           */}
        {/* ======================================================== */}
        {activeTab === "roadmap" && (
          <div className="space-y-4">
            {/* A paused turn's decision buttons belong on the first tab too */}
            {node.type === "approval" && run?.status === "WAITING_APPROVAL" && <ApprovalBanner run={run} />}

            {/* Guardrail checks, MCP research, change requests, run report */}
            <NodeInsights node={node} />

            {/* Primary Objective Card */}
            <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 space-y-1.5">
              <span className="text-[10px] font-bold uppercase tracking-wider text-slate-500 block">
                Target Objective & Goal
              </span>
              <p className="text-sm font-semibold text-slate-800 leading-relaxed">
                {node.details?.goal || node.details?.taskDescription || node.subtitle}
              </p>
            </div>

            {/* Incomplete / Upcoming Roadmap Banner (not for steps that already failed) */}
            {!isCompleted && !isFailed && (
              <div className="p-3.5 rounded-xl bg-blue-50/70 border border-blue-200 space-y-2">
                <div className="flex items-center gap-2 text-blue-900 font-bold text-xs">
                  <PlayCircle className="w-4 h-4 text-blue-600" />
                  <span>Upcoming Execution Blueprint</span>
                </div>
                <p className="text-[11.5px] text-blue-800 leading-relaxed">
                  {isRunning
                    ? "This specialist is currently active. Processing instructions, generating codebase diffs, and formatting artifacts."
                    : isWaitingApproval
                      ? "Execution paused at HITL risk gate. Action is blocked until explicitly confirmed by user."
                      : "Scheduled in the DAG execution queue. This agent will spawn automatically as soon as upstream prerequisites complete."}
                </p>
              </div>
            )}

            {/* Dependency Chain & Handoff Contract */}
            <div className="p-4 rounded-xl bg-white border border-slate-200 shadow-xs space-y-3">
              <span className="text-[10px] font-bold uppercase tracking-wider text-slate-500 block">
                DAG Contract & Dependencies
              </span>

              {/* Upstream Dependencies */}
              <div className="space-y-1.5">
                <span className="text-slate-600 font-medium block text-[11px]">
                  Upstream Prerequisites:
                </span>
                {dependsOn.length > 0 ? (
                  <div className="space-y-1">
                    {dependsOn.map((dep: string, i: number) => (
                      <div
                        key={i}
                        className="px-2.5 py-1.5 rounded-lg bg-slate-50 border border-slate-200 flex items-center justify-between font-mono text-[11px]"
                      >
                        <span className="text-slate-700 truncate">{dep}</span>
                        <span className="px-2 py-0.5 rounded text-[10px] bg-slate-200 text-slate-700 font-sans font-medium">
                          Prerequisite
                        </span>
                      </div>
                    ))}
                  </div>
                ) : (
                  <div className="px-2.5 py-1.5 rounded-lg bg-emerald-50/60 border border-emerald-200 text-emerald-800 font-medium text-[11px]">
                    ✓ Root Node (No upstream blockers • Starts in parallel)
                  </div>
                )}
              </div>

              {/* Downstream Handoff */}
              <div className="space-y-1.5 pt-2 border-t border-slate-100">
                <span className="text-slate-600 font-medium block text-[11px]">
                  Downstream Destination:
                </span>
                <div className="px-2.5 py-1.5 rounded-lg bg-slate-50 border border-slate-200 flex items-center gap-2 text-[11px] text-slate-700 font-medium">
                  <ArrowRight className="w-3.5 h-3.5 text-blue-600 shrink-0" />
                  <span>
                    {handedOffTo === "fleet_convergence"
                      ? "Fleet Convergence Join (Unifies with all parallel streams)"
                      : handedOffTo
                        ? `Handoff to: ${handedOffTo}`
                        : "Next Pipeline Stage & Verification"}
                  </span>
                </div>
              </div>
            </div>

            {/* Milestone Checklist: Completed vs In-Flight vs Upcoming */}
            <div className="p-4 rounded-xl bg-white border border-slate-200 shadow-xs space-y-2.5">
              <span className="text-[10px] font-bold uppercase tracking-wider text-slate-500 block">
                Execution Milestones
              </span>

              <div className="space-y-2 text-[11.5px]">
                {/* Milestone 1: Requirements analysis */}
                <div className="flex items-start gap-2.5">
                  <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />
                  <div className="leading-snug">
                    <span className="font-semibold text-slate-800">Task Objective Analyzed</span>
                    <p className="text-[10.5px] text-slate-500">Decomposed and allocated to this specialist track.</p>
                  </div>
                </div>

                {/* Milestone 2: Upstream dependency wait */}
                <div className="flex items-start gap-2.5">
                  {isIdle ? (
                    <Clock className="w-4 h-4 text-amber-500 shrink-0 mt-0.5" />
                  ) : (
                    <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />
                  )}
                  <div className="leading-snug">
                    <span className={`font-semibold ${isIdle ? "text-amber-800" : "text-slate-800"}`}>
                      Prerequisite Handoffs Resolved
                    </span>
                    <p className="text-[10.5px] text-slate-500">
                      {isIdle ? "Waiting for preceding stream nodes to complete." : "Prerequisites verified and ready."}
                    </p>
                  </div>
                </div>

                {/* Milestone 3: Execution / Code implementation */}
                <div className="flex items-start gap-2.5">
                  {isCompleted ? (
                    <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />
                  ) : isRunning ? (
                    <span className="w-4 h-4 rounded-full border-2 border-blue-600 border-t-transparent animate-spin shrink-0 mt-0.5" />
                  ) : (
                    <span className="w-4 h-4 rounded-full border border-slate-300 shrink-0 mt-0.5" />
                  )}
                  <div className="leading-snug">
                    <span className={`font-semibold ${isRunning ? "text-blue-700" : isCompleted ? "text-slate-800" : "text-slate-400"}`}>
                      Code & Artifact Generation
                    </span>
                    <p className="text-[10.5px] text-slate-500">
                      {isCompleted
                        ? "Implemented patch, generated artifacts, and recorded telemetry."
                        : isRunning
                          ? "Actively producing file changes and verifying syntax..."
                          : "Will execute once upstream tasks finish."}
                    </p>
                  </div>
                </div>

                {/* Milestone 4: Handoff & Convergence */}
                <div className="flex items-start gap-2.5">
                  {isCompleted ? (
                    <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />
                  ) : (
                    <span className="w-4 h-4 rounded-full border border-slate-300 shrink-0 mt-0.5" />
                  )}
                  <div className="leading-snug">
                    <span className={`font-semibold ${isCompleted ? "text-slate-800" : "text-slate-400"}`}>
                      Pipeline Convergence Handoff
                    </span>
                    <p className="text-[10.5px] text-slate-500">
                      {isCompleted
                        ? "Artifacts staged and handed off to the unified review stage."
                        : "Pending agent completion."}
                    </p>
                  </div>
                </div>
              </div>
            </div>

            {/* Output Summary if Available */}
            {node.details?.output && (
              <div className="space-y-1.5">
                <span className="text-[11px] font-bold text-slate-700 block">
                  Agent Generated Summary
                </span>
                <div className="p-3 rounded-xl bg-slate-900 text-emerald-400 font-mono text-[11px] leading-relaxed whitespace-pre-wrap max-h-[220px] overflow-y-auto">
                  {node.details.output}
                </div>
              </div>
            )}
          </div>
        )}

        {/* ======================================================== */}
        {/* TAB 2: CODE & ARTIFACTS                                  */}
        {/* ======================================================== */}
        {activeTab === "artifacts" && (
          <div className="space-y-4">
            {/* Unified Git Diff Viewer (for Coder or subagents with diffs) */}
            {(run?.appliedPatch || node.details?.diff_snippet || node.details?.current_diff) ? (
              <div className="space-y-2">
                <div className="flex items-center justify-between">
                  <span className="text-[11px] font-bold text-slate-700">Unified Git Diff</span>
                  <span className="text-[10.5px] text-slate-500 font-mono">Lines modified</span>
                </div>
                <div className="rounded-xl border border-slate-200 overflow-hidden max-h-[480px]">
                  <DiffViewer patch={run?.appliedPatch || node.details?.diff_snippet || node.details?.current_diff} />
                </div>
              </div>
            ) : null}

            {/* Created Files List */}
            {node.details?.artifacts?.created_files?.length > 0 && (
              <div className="space-y-1.5">
                <span className="text-[11px] font-bold text-slate-700 block">
                  Scaffolded / Created Files ({node.details.artifacts.created_files.length})
                </span>
                <div className="space-y-1 max-h-[200px] overflow-y-auto">
                  {node.details.artifacts.created_files.map((file: string, i: number) => (
                    <div
                      key={i}
                      className="px-2.5 py-1 rounded bg-slate-50 border border-slate-200 font-mono text-[11px] text-slate-700 flex items-center gap-2"
                    >
                      <FileCode className="w-3.5 h-3.5 text-blue-600 shrink-0" />
                      <span className="truncate">{file}</span>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {/* Target Code Files (from Indexer) */}
            {node.details?.identified_targets?.length > 0 && (
              <div className="space-y-1.5">
                <span className="text-[11px] font-bold text-slate-700 block">
                  Targeted Existing Code Files ({node.details.identified_targets.length})
                </span>
                <div className="flex flex-wrap gap-1.5">
                  {node.details.identified_targets.map((tgt: string, i: number) => (
                    <span
                      key={i}
                      className="px-2.5 py-1 rounded bg-emerald-50 border border-emerald-200 text-emerald-800 font-mono text-[11px]"
                    >
                      {tgt}
                    </span>
                  ))}
                </div>
              </div>
            )}

            {/* Directory Tree Preview (Indexer) */}
            {node.details?.tree_preview && (
              <div className="space-y-1.5">
                <span className="text-[11px] font-bold text-slate-700 block">
                  Repository Directory Tree
                </span>
                <pre className="p-3 rounded-xl bg-slate-900 text-slate-200 font-mono text-[10.5px] leading-relaxed overflow-x-auto whitespace-pre max-h-[260px]">
                  {node.details.tree_preview}
                </pre>
              </div>
            )}

            {/* Writer Specialist File Preview */}
            {node.details?.artifacts?.filename && (
              <div className="space-y-1.5">
                <div className="flex items-center justify-between text-xs font-semibold text-slate-800">
                  <span>File: <code>{node.details.artifacts.filename}</code></span>
                  <span className="text-emerald-600">{node.details.artifacts.word_count || 0} words</span>
                </div>
                {node.details.artifacts.preview && (
                  <pre className="p-3 rounded-xl bg-slate-900 text-slate-200 font-mono text-[10.5px] leading-relaxed overflow-x-auto whitespace-pre max-h-[180px]">
                    {node.details.artifacts.preview}
                  </pre>
                )}
              </div>
            )}

            {/* Backend Exposed Endpoints */}
            {node.details?.artifacts?.endpoints && (
              <div className="space-y-1.5">
                <span className="text-[11px] font-bold text-slate-700 block">
                  Exposed Backend Endpoints
                </span>
                <div className="flex flex-wrap gap-1.5">
                  {node.details.artifacts.endpoints.map((ep: string, idx: number) => (
                    <span key={idx} className="px-2 py-0.5 rounded bg-blue-50 border border-blue-200 text-blue-800 font-mono text-[11px]">
                      {ep}
                    </span>
                  ))}
                </div>
              </div>
            )}

            {/* Research Facts */}
            {node.details?.artifacts?.key_facts && (
              <div className="space-y-1.5">
                <span className="text-[11px] font-bold text-slate-700 block">
                  Domain Knowledge Facts
                </span>
                <ul className="list-disc list-inside space-y-1 text-slate-700 text-[11px] leading-relaxed bg-slate-50 p-3 rounded-xl border border-slate-200">
                  {node.details.artifacts.key_facts.map((fact: string, idx: number) => (
                    <li key={idx}>{fact}</li>
                  ))}
                </ul>
              </div>
            )}

            {/* Media Asset Preview */}
            {node.details?.artifacts?.url && (
              <div className="space-y-2 p-3 rounded-xl bg-slate-50 border border-slate-200">
                <span className="text-[11px] font-bold text-slate-700 block">
                  Verified Visual Asset
                </span>
                <a
                  href={node.details.artifacts.url}
                  target="_blank"
                  rel="noreferrer"
                  className="text-blue-600 underline font-mono text-[11px] truncate block"
                >
                  {node.details.artifacts.url}
                </a>
              </div>
            )}

            {/* HITL Risk Gate Approval Banner */}
            {node.type === "approval" && run && (
              <div className="space-y-3">
                <ApprovalBanner run={run} />
              </div>
            )}

            {/* If node is idle or has no code changes */}
            {!run?.appliedPatch &&
              !node.details?.diff_snippet &&
              !node.details?.artifacts?.created_files?.length &&
              !node.details?.artifacts?.preview &&
              !node.details?.identified_targets?.length &&
              !node.details?.tree_preview &&
              node.type !== "approval" && (
                <div className="p-8 text-center text-slate-400 bg-slate-50 rounded-xl border border-dashed border-slate-200">
                  <FileCode className="w-8 h-8 text-slate-300 mx-auto mb-2" />
                  <p className="text-xs font-semibold text-slate-600 mb-0.5">
                    {isIdle ? "Awaiting Execution" : "No Code Changes Staged"}
                  </p>
                  <p className="text-[11px] text-slate-400">
                    {isIdle
                      ? "Code changes and artifacts will populate as soon as this agent begins work."
                      : "This specialist completed without generating direct filesystem patches."}
                  </p>
                </div>
              )}
          </div>
        )}

        {/* ======================================================== */}
        {/* TAB 3: TELEMETRY & RAW LOGS                              */}
        {/* ======================================================== */}
        {activeTab === "telemetry" && (
          <div className="space-y-4">
            {/* Metadata Grid */}
            <div className="grid grid-cols-2 gap-2 text-xs">
              <div className="p-3 rounded-xl bg-slate-50 border border-slate-200">
                <span className="text-[10px] uppercase font-bold text-slate-500 block">Node ID</span>
                <span className="font-mono text-slate-800 text-[11px] truncate block mt-0.5">
                  {node.id}
                </span>
              </div>
              <div className="p-3 rounded-xl bg-slate-50 border border-slate-200">
                <span className="text-[10px] uppercase font-bold text-slate-500 block">Specialist Role</span>
                <span className="font-mono text-slate-800 text-[11px] truncate block mt-0.5">
                  {node.subagentRole || node.type}
                </span>
              </div>
              {node.details?.stream_id && (
                <div className="p-3 rounded-xl bg-slate-50 border border-slate-200">
                  <span className="text-[10px] uppercase font-bold text-slate-500 block">Stream Track</span>
                  <span className="font-mono text-slate-800 text-[11px] truncate block mt-0.5">
                    {node.details.stream_id}
                  </span>
                </div>
              )}
              {node.rawStep?.step_number !== undefined && (
                <div className="p-3 rounded-xl bg-slate-50 border border-slate-200">
                  <span className="text-[10px] uppercase font-bold text-slate-500 block">Convex Step #</span>
                  <span className="font-mono text-slate-800 text-[11px] block mt-0.5 font-bold">
                    {node.rawStep.step_number}
                  </span>
                </div>
              )}
            </div>

            {/* Sandbox Tester Console Logs (if tester node) */}
            {node.type === "tester" && (
              <div className="space-y-1.5">
                <span className="text-[11px] font-bold text-slate-700 block">
                  Pytest Sandbox Terminal Stdout/Stderr
                </span>
                <pre className="p-3 rounded-xl bg-slate-900 text-slate-200 font-mono text-[10.5px] leading-relaxed overflow-x-auto whitespace-pre max-h-[350px]">
                  {run?.testOutput || node.details?.output_snippet || "All test assertions executed cleanly."}
                </pre>
              </div>
            )}

            {/* Raw JSON Inspector */}
            <div className="space-y-1.5">
              <div className="flex items-center justify-between">
                <span className="text-[11px] font-bold text-slate-700">Raw Node Details JSON</span>
                <button
                  onClick={handleCopyJson}
                  className="text-blue-600 hover:text-blue-800 font-semibold text-[10.5px] flex items-center gap-1 cursor-pointer"
                >
                  {copiedJson ? <Check className="w-3 h-3 text-emerald-600" /> : <Copy className="w-3 h-3" />}
                  {copiedJson ? "Copied" : "Copy Payload"}
                </button>
              </div>
              <pre className="p-3 rounded-xl bg-slate-900 text-slate-200 font-mono text-[10px] leading-relaxed overflow-x-auto whitespace-pre max-h-[300px]">
                {JSON.stringify(node.details || node.rawStep || {}, null, 2)}
              </pre>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
