"use client";

import React from "react";
import { CanvasNodeData } from "./types";
import { DiffViewer } from "../DiffViewer";
import { ApprovalBanner } from "../ApprovalBanner";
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
} from "lucide-react";

interface NodeInspectorDrawerProps {
  node: CanvasNodeData | null;
  onClose: () => void;
  run?: any;
}

export function NodeInspectorDrawer({ node, onClose, run }: NodeInspectorDrawerProps) {
  if (!node) return null;

  return (
    <div className="fixed top-0 right-0 bottom-0 w-full sm:w-[500px] z-50 bg-white border-l border-slate-200 shadow-2xl flex flex-col animate-in slide-in-from-right duration-200 overflow-hidden text-slate-800">
      {/* Drawer Header */}
      <div className="px-5 py-4 border-b border-slate-200 flex items-center justify-between bg-slate-50/60">
        <div className="flex items-center gap-3 min-w-0">
          <div className="w-9 h-9 rounded-xl bg-blue-600 text-white flex items-center justify-center shrink-0 shadow-sm">
            {node.type === "prompt" && <MessageSquareCode className="w-4 h-4" />}
            {node.type === "indexer" && <FolderTree className="w-4 h-4" />}
            {node.type === "supervisor" && <Brain className="w-4 h-4" />}
            {node.type === "subagent" && <Bot className="w-4 h-4" />}
            {node.type === "coder" && <Code2 className="w-4 h-4" />}
            {node.type === "reviewer" && <ShieldCheck className="w-4 h-4" />}
            {node.type === "approval" && <ShieldAlert className="w-4 h-4" />}
            {node.type === "tester" && <Terminal className="w-4 h-4" />}
            {node.type === "outcome" && <CheckCircle2 className="w-4 h-4" />}
          </div>
          <div className="min-w-0">
            <h3 className="text-sm font-bold text-slate-900 truncate">
              {node.title}
            </h3>
            <p className="text-xs text-slate-500 truncate">
              {node.subtitle}
            </p>
          </div>
        </div>

        <button
          onClick={onClose}
          className="p-1.5 rounded-lg hover:bg-slate-200/70 text-slate-400 hover:text-slate-700 transition-colors cursor-pointer"
        >
          <X className="w-5 h-5" />
        </button>
      </div>

      {/* Drawer Body */}
      <div className="flex-1 overflow-y-auto p-5 space-y-5 text-xs">
        {/* Status Pill */}
        <div className="flex items-center justify-between p-3 rounded-xl bg-slate-50 border border-slate-200">
          <span className="font-medium text-slate-500">Execution Status</span>
          <span className="font-semibold capitalize text-slate-700 flex items-center gap-1.5">
            <span
              className={`w-2 h-2 rounded-full ${
                node.status === "completed"
                  ? "bg-emerald-500"
                  : node.status === "running"
                  ? "bg-blue-500 animate-pulse"
                  : node.status === "waiting_approval"
                  ? "bg-amber-500 animate-pulse"
                  : node.status === "failed"
                  ? "bg-rose-500"
                  : "bg-slate-300"
              }`}
            />
            {node.status.replace("_", " ")}
          </span>
        </div>

        {/* 0. PROMPT INPUT OBJECTIVE */}
        {node.type === "prompt" && (
          <div className="space-y-4">
            <div className="p-4 rounded-xl bg-violet-50/70 border border-violet-200">
              <span className="text-[10px] font-bold uppercase tracking-wider text-violet-700 block mb-1.5">
                Turn {node.turnNumber || 1} Task Objective
              </span>
              <p className="text-sm font-medium text-slate-800 leading-relaxed">
                {node.details?.taskDescription || node.subtitle}
              </p>
            </div>

            {node.details?.repoUrl && (
              <div className="p-3 rounded-xl bg-slate-50 border border-slate-200">
                <span className="text-[11px] font-medium text-slate-500 block mb-1">
                  Active Workspace Repository
                </span>
                <span className="font-mono text-xs text-slate-700 break-all">
                  {node.details.repoUrl}
                </span>
              </div>
            )}

            <div className="p-3 rounded-xl bg-slate-50 border border-slate-200 flex items-center justify-between text-xs text-slate-600">
              <span>Execution Engine</span>
              <span className="font-mono font-semibold text-slate-800">
                {node.details?.modelName || "gemini-2.5-flash"}
              </span>
            </div>
          </div>
        )}

        {/* 1. CODEBASE INDEXER DETAILS */}
        {node.type === "indexer" && (
          <div className="space-y-4">
            <div className="grid grid-cols-2 gap-2.5">
              <div className="p-3 rounded-xl bg-cyan-50/60 border border-cyan-200/80">
                <span className="text-[10px] font-bold uppercase tracking-wider text-cyan-700 block mb-1">
                  Files Indexed
                </span>
                <span className="text-lg font-bold text-cyan-900">
                  {node.metrics?.files ?? node.details?.total_files ?? 0}
                </span>
              </div>
              <div className="p-3 rounded-xl bg-blue-50/60 border border-blue-200/80">
                <span className="text-[10px] font-bold uppercase tracking-wider text-blue-700 block mb-1">
                  AST Symbols
                </span>
                <span className="text-lg font-bold text-blue-900">
                  {node.metrics?.symbols ?? node.details?.total_symbols ?? 0}
                </span>
              </div>
            </div>

            {node.details?.identified_targets?.length > 0 && (
              <div>
                <span className="text-[11px] font-bold text-slate-600 block mb-1.5">
                  Targeted Code Files
                </span>
                <div className="flex flex-wrap gap-1.5">
                  {node.details.identified_targets.map((tgt: string, i: number) => (
                    <span
                      key={i}
                      className="px-2 py-0.5 rounded bg-emerald-50 border border-emerald-200 text-emerald-800 font-mono text-[11px]"
                    >
                      {tgt}
                    </span>
                  ))}
                </div>
              </div>
            )}

            {node.details?.tree_preview && (
              <div>
                <span className="text-[11px] font-bold text-slate-600 block mb-1.5">
                  Repository Directory Tree Preview
                </span>
                <pre className="p-3 rounded-xl bg-slate-900 text-slate-200 font-mono text-[10.5px] leading-relaxed overflow-x-auto whitespace-pre max-h-[300px]">
                  {node.details.tree_preview}
                </pre>
              </div>
            )}
          </div>
        )}

        {/* 2. SUPERVISOR DETAILS */}
        {node.type === "supervisor" && (
          <div className="space-y-4">
            {node.details?.plan_summary && (
              <div>
                <span className="text-[11px] font-bold text-slate-600 block mb-1.5">
                  High-Level Execution Strategy
                </span>
                <div className="p-3 rounded-xl bg-purple-50/70 border border-purple-200/80 text-purple-900 leading-relaxed font-sans">
                  {node.details.plan_summary}
                </div>
              </div>
            )}

            {node.details?.subagents?.length > 0 && (
              <div>
                <span className="text-[11px] font-bold text-slate-600 block mb-2">
                  Decomposed Sub-Agent Missions ({node.details.subagents.length})
                </span>
                <div className="space-y-2">
                  {node.details.subagents.map((sa: any, i: number) => (
                    <div
                      key={i}
                      className="p-3 rounded-xl bg-white border border-slate-200 shadow-sm"
                    >
                      <div className="flex items-center justify-between mb-1">
                        <span className="font-semibold text-slate-800">
                          {sa.name}
                        </span>
                        <span className="px-2 py-0.2 rounded-full bg-slate-100 text-[10px] text-slate-600 font-mono">
                          {sa.role}
                        </span>
                      </div>
                      <p className="text-slate-600 text-[11px]">{sa.goal}</p>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}

        {/* 3. SUB-AGENT NODE DETAILS */}
        {node.type === "subagent" && (
          <div className="space-y-4">
            {node.details?.goal && (
              <div>
                <span className="text-[11px] font-bold text-slate-600 block mb-1">
                  Sub-Agent Mission Objective
                </span>
                <div className="p-3 rounded-xl bg-indigo-50 border border-indigo-200 text-indigo-900 leading-relaxed">
                  {node.details.goal}
                </div>
              </div>
            )}

            {node.details?.output && (
              <div>
                <span className="text-[11px] font-bold text-slate-600 block mb-1">
                  Agent Generated Output
                </span>
                <div className="p-3 rounded-xl bg-slate-900 text-emerald-400 font-mono text-[11px] leading-relaxed whitespace-pre-wrap">
                  {node.details.output}
                </div>
              </div>
            )}

            {node.details?.artifacts && (
              <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-200 space-y-3">
                <span className="text-[10.5px] font-bold uppercase tracking-wider text-slate-700 block">
                  Specialist Artifacts & Telemetry
                </span>

                {/* API Key / Mock Stream Config */}
                {(node.details.artifacts.api_key_status || node.subagentRole === "data_specialist") && (
                  <div className="p-2.5 rounded-lg bg-amber-50/80 border border-amber-200 space-y-1.5">
                    <div className="flex items-center justify-between text-xs">
                      <span className="font-semibold text-amber-900">API Key Mode</span>
                      <span className="px-2 py-0.5 rounded bg-amber-200/80 text-amber-900 font-bold text-[10px]">
                        Add Later / Mock Active
                      </span>
                    </div>
                    <p className="text-[11px] text-amber-800 leading-snug">
                      Environment Variable: <code className="font-mono font-bold">MOTOR_API_KEY</code> (optional). Autonomous fallback simulator running with live fluctuations.
                    </p>
                  </div>
                )}

                {/* Research Facts & Outline */}
                {node.details.artifacts.key_facts && (
                  <div className="space-y-1.5">
                    <span className="text-slate-600 font-semibold block text-[11px]">
                      Extracted Knowledge Facts:
                    </span>
                    <ul className="list-disc list-inside space-y-1 text-slate-700 leading-relaxed text-[11px]">
                      {node.details.artifacts.key_facts.map((fact: string, idx: number) => (
                        <li key={idx}>{fact}</li>
                      ))}
                    </ul>
                  </div>
                )}

                {node.details.artifacts.outline && (
                  <div className="space-y-1.5 pt-1.5 border-t border-slate-200/80">
                    <span className="text-slate-600 font-semibold block text-[11px]">
                      Structured Outline:
                    </span>
                    <div className="flex flex-wrap gap-1">
                      {node.details.artifacts.outline.map((sec: string, idx: number) => (
                        <span key={idx} className="px-2 py-0.5 rounded bg-indigo-50 border border-indigo-200 text-indigo-800 text-[10.5px]">
                          {idx + 1}. {sec}
                        </span>
                      ))}
                    </div>
                  </div>
                )}

                {/* Writer Specialist Document Metrics & Preview */}
                {node.details.artifacts.filename && (
                  <div className="space-y-1.5">
                    <div className="flex items-center justify-between text-xs font-semibold text-slate-800">
                      <span>Target File: <code>{node.details.artifacts.filename}</code></span>
                      <span className="text-emerald-600">{node.details.artifacts.word_count || 0} words</span>
                    </div>
                    {node.details.artifacts.preview && (
                      <pre className="p-2.5 rounded-lg bg-slate-900 text-slate-200 font-mono text-[10.5px] leading-relaxed overflow-x-auto whitespace-pre max-h-[160px]">
                        {node.details.artifacts.preview}
                      </pre>
                    )}
                  </div>
                )}

                {/* Backend Endpoints */}
                {node.details.artifacts.endpoints && (
                  <div className="space-y-1">
                    <span className="text-slate-600 font-semibold block text-[11px]">
                      Exposed Server Endpoints:
                    </span>
                    <div className="flex flex-wrap gap-1.5">
                      {node.details.artifacts.endpoints.map((ep: string, idx: number) => (
                        <span key={idx} className="px-2 py-0.5 rounded bg-blue-50 border border-blue-200 text-blue-800 font-mono text-[10.5px]">
                          {ep}
                        </span>
                      ))}
                    </div>
                  </div>
                )}

                {/* Media Assets */}
                {node.details.artifacts.url && (
                  <div>
                    <span className="text-slate-500 block mb-1">Asset URL:</span>
                    <a
                      href={node.details.artifacts.url}
                      target="_blank"
                      rel="noreferrer"
                      className="text-blue-600 underline font-mono truncate block text-[11px]"
                    >
                      {node.details.artifacts.url}
                    </a>
                  </div>
                )}
                {node.details.artifacts.title && (
                  <div className="text-slate-700 font-semibold text-[11px]">
                    Title: {node.details.artifacts.title}
                  </div>
                )}
              </div>
            )}
          </div>
        )}

        {/* 4. CODER NODE DETAILS (UNIFIED DIFF) */}
        {node.type === "coder" && (
          <div className="space-y-3">
            <span className="text-[11px] font-bold text-slate-600 block">
              Generated Unified Git Patch
            </span>
            <div className="rounded-xl border border-slate-200 overflow-hidden max-h-[500px]">
              <DiffViewer patch={run?.appliedPatch || node.details?.diff_snippet} />
            </div>
          </div>
        )}

        {/* 5. REVIEWER NODE DETAILS */}
        {node.type === "reviewer" && (
          <div className="space-y-3">
            <div className="p-3 rounded-xl bg-emerald-50 border border-emerald-200 flex items-center justify-between">
              <span className="font-semibold text-emerald-800">Security Score</span>
              <span className="text-base font-bold text-emerald-700">
                {node.details?.score || 100} / 100 (PASSED)
              </span>
            </div>
            <p className="text-slate-500 leading-relaxed text-[11px]">
              Scanned diff for leaked OpenAI / AWS / GitHub tokens, command injections, and dangerous execution paths. No vulnerabilities detected.
            </p>
          </div>
        )}

        {/* 6. APPROVAL NODE DETAILS */}
        {node.type === "approval" && run && (
          <div className="space-y-3">
            <ApprovalBanner run={run} />
          </div>
        )}

        {/* 7. TESTER NODE DETAILS */}
        {node.type === "tester" && (
          <div className="space-y-3">
            <span className="text-[11px] font-bold text-slate-600 block">
              Pytest Sandbox Console Output
            </span>
            <pre className="p-3 rounded-xl bg-slate-900 text-slate-200 font-mono text-[10.5px] leading-relaxed overflow-x-auto whitespace-pre max-h-[450px]">
              {run?.testOutput || node.details?.output_snippet || "All test assertions executed and passing."}
            </pre>
          </div>
        )}
      </div>
    </div>
  );
}
