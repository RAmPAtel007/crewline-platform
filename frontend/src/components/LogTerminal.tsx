"use client";

import { AlertCircle, CheckCircle2, Clock, Terminal, XCircle } from "lucide-react";

export interface StepItem {
  _id: string;
  stepNumber: number;
  nodeName: string;
  status: string;
  details: any;
  timestamp: string;
}

interface LogTerminalProps {
  steps: StepItem[];
  testOutput?: string;
  errorMessage?: string;
}

export function LogTerminal({ steps, testOutput, errorMessage }: LogTerminalProps) {
  return (
    <div className="h-full flex flex-col bg-slate-950 border-l border-slate-800/80 font-mono text-xs">
      {/* Header */}
      <div className="p-3.5 border-b border-slate-800 flex items-center justify-between bg-slate-900/60">
        <div className="flex items-center gap-2 text-slate-300">
          <Terminal className="w-4 h-4 text-blue-400" />
          <span className="font-semibold text-xs">Agent Step Telemetry & Logs</span>
        </div>
        <span className="text-[11px] text-slate-500">{steps.length} Steps</span>
      </div>

      {/* Main log content */}
      <div className="flex-1 overflow-y-auto p-4 space-y-4">
        {/* Step telemetry entries */}
        {steps.length > 0 && (
          <div className="space-y-2">
            <div className="text-[11px] uppercase tracking-wider text-slate-500 font-semibold mb-2">
              Execution Timeline
            </div>
            {steps.map((step) => {
              const isPassed = step.status === "completed";
              return (
                <div
                  key={step._id}
                  className="p-2.5 rounded-lg bg-slate-900/60 border border-slate-800/80 flex items-start gap-2.5 text-xs"
                >
                  <div className="mt-0.5">
                    {isPassed ? (
                      <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400" />
                    ) : (
                      <XCircle className="w-3.5 h-3.5 text-rose-400" />
                    )}
                  </div>
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center justify-between">
                      <span className="font-semibold text-slate-200 capitalize">
                        {step.nodeName.startsWith("subagent:") ? (
                          <span className="flex items-center gap-1.5 text-blue-400 font-mono">
                            🤖 Sub-Agent: {step.details?.name || step.nodeName.replace("subagent:", "")}
                          </span>
                        ) : step.nodeName === "supervisor" ? (
                          <span className="flex items-center gap-1.5 text-purple-400 font-mono">
                            🧠 Lead Supervisor (Task Decomposition)
                          </span>
                        ) : step.nodeName === "codebase_indexer" ? (
                          <span className="flex items-center gap-1.5 text-cyan-400 font-mono">
                            🔍 Codebase Intelligence (AST & File Indexer)
                          </span>
                        ) : (
                          `Step ${step.stepNumber}: ${step.nodeName} Node`
                        )}
                      </span>
                      <span className="text-[10px] text-slate-500">
                        {new Date(step.timestamp).toLocaleTimeString([], {
                          hour: "2-digit",
                          minute: "2-digit",
                          second: "2-digit",
                        })}
                      </span>
                    </div>
                    {step.details && (
                      <div className="mt-1 text-[11px] text-slate-400 space-y-1">
                        {step.nodeName === "codebase_indexer" && (
                          <div className="mt-1.5 space-y-2">
                            <div className="flex flex-wrap items-center gap-2">
                              <span className="px-2 py-0.5 rounded bg-cyan-950/60 border border-cyan-700/50 text-cyan-300 font-mono text-[10px]">
                                {step.details.total_files || 0} Files Indexed
                              </span>
                              <span className="px-2 py-0.5 rounded bg-blue-950/60 border border-blue-700/50 text-blue-300 font-mono text-[10px]">
                                {step.details.total_symbols || 0} AST Symbols Extracted
                              </span>
                              {step.details.identified_targets?.length > 0 && (
                                <span className="px-2 py-0.5 rounded bg-emerald-950/60 border border-emerald-700/50 text-emerald-300 font-mono text-[10px]">
                                  Targets: {step.details.identified_targets.join(", ")}
                                </span>
                              )}
                            </div>
                            {step.details.tree_preview && (
                              <div className="p-2 rounded bg-slate-950 border border-slate-800 text-[10px] text-slate-300 font-mono whitespace-pre overflow-x-auto leading-relaxed">
                                {step.details.tree_preview}
                              </div>
                            )}
                          </div>
                        )}
                        {step.details.goal && (
                          <div className="text-slate-300 bg-slate-800/60 p-2 rounded border border-slate-700/50">
                            <span className="text-[10px] uppercase font-bold text-slate-400 block mb-0.5">Sub-Agent Mission</span>
                            {step.details.goal}
                          </div>
                        )}
                        {step.details.output && (
                          <div className="text-emerald-300 font-mono text-[10.5px]">
                            ✔ {step.details.output}
                          </div>
                        )}
                        {step.details.artifacts && (
                          <div className="mt-1 p-2 bg-blue-950/30 border border-blue-500/20 rounded text-[10.5px]">
                            <span className="text-[10px] uppercase tracking-wider text-blue-400 font-bold block mb-1">
                              📦 Artifact Handoff to Peer Agents
                            </span>
                            {step.details.artifacts.url && (
                              <div className="truncate text-slate-300">
                                Asset URL: <span className="text-blue-300 underline">{step.details.artifacts.url}</span>
                              </div>
                            )}
                            {step.details.artifacts.title && (
                              <div className="text-slate-300">Title: {step.details.artifacts.title}</div>
                            )}
                          </div>
                        )}
                        {step.details.plan_summary && (
                          <div className="text-slate-300 whitespace-pre-wrap bg-slate-800/40 p-2 rounded">
                            {step.details.plan_summary}
                          </div>
                        )}
                        {step.details.attempt && <span>Attempt #{step.details.attempt} &bull; </span>}
                        {step.details.patch_applied !== undefined && (
                          <span className={step.details.patch_applied ? "text-emerald-400" : "text-rose-400"}>
                            Patch {step.details.patch_applied ? "Applied" : "Failed"}
                          </span>
                        )}
                        {step.details.test_passed !== undefined && (
                          <span className={step.details.test_passed ? "text-emerald-400" : "text-rose-400"}>
                            Tests {step.details.test_passed ? "Passed" : "Failed"}
                          </span>
                        )}
                      </div>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        )}

        {/* Error message alert */}
        {errorMessage && (
          <div className="p-3 rounded-xl bg-rose-950/30 border border-rose-500/30 text-rose-300">
            <div className="flex items-center gap-1.5 font-semibold text-xs text-rose-200 mb-1">
              <AlertCircle className="w-4 h-4 text-rose-400" />
              <span>Orchestrator Alert</span>
            </div>
            <p className="text-xs">{errorMessage}</p>
          </div>
        )}

        {/* Test Output / Pytest Console */}
        {testOutput && (
          <div className="space-y-1.5">
            <div className="text-[11px] uppercase tracking-wider text-slate-500 font-semibold">
              Pytest Sandbox Console Output
            </div>
            <div className="p-3 rounded-xl bg-slate-900 border border-slate-800 text-[11px] text-slate-300 whitespace-pre-wrap leading-relaxed max-h-[300px] overflow-y-auto">
              {testOutput}
            </div>
          </div>
        )}

        {steps.length === 0 && !testOutput && !errorMessage && (
          <div className="h-full flex flex-col items-center justify-center p-8 text-center text-slate-500 text-xs">
            <Clock className="w-8 h-8 mb-2 opacity-30" />
            <span>Select a task or launch a run to view step execution logs.</span>
          </div>
        )}
      </div>
    </div>
  );
}
