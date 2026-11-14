"use client";

import { useState, useEffect, useMemo } from "react";
import { useQuery, useMutation } from "convex/react";
import { api } from "convex/_generated/api";
import { Id } from "convex/_generated/dataModel";

import { RunList } from "@/components/RunList";
import type { RunItem } from "@/components/RunList";
import { WorkflowCanvas } from "@/components/canvas/WorkflowCanvas";
import { WorkspaceHeader } from "@/components/canvas/WorkspaceHeader";
import { PersistentCommandBar } from "@/components/canvas/PersistentCommandBar";
import { NodeInspectorDrawer } from "@/components/canvas/NodeInspectorDrawer";
import { CodebaseExplorerDrawer } from "@/components/canvas/CodebaseExplorerDrawer";
import { X, History, Sparkles, FolderCode, Loader2 } from "lucide-react";

export default function DashboardPage() {
  const [activeRepo, setActiveRepo] = useState<string>("toy_repos/math_calculator");
  const [sessionId, setSessionId] = useState<string>("sess-default");
  const [selectedRunId, setSelectedRunId] = useState<string | null>(null);
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);
  const [selectedNodeData, setSelectedNodeData] = useState<any>(null);
  const [isHistoryDrawerOpen, setIsHistoryDrawerOpen] = useState<boolean>(false);
  const [isCodebaseExplorerOpen, setIsCodebaseExplorerOpen] = useState<boolean>(false);
  const [isSubmitting, setIsSubmitting] = useState<boolean>(false);

  useEffect(() => {
    try {
      const saved = sessionStorage.getItem("crewline_session_id");
      if (saved) {
        setSessionId(saved);
      } else {
        const generated = `sess-${Math.random().toString(36).substring(2, 9)}`;
        sessionStorage.setItem("crewline_session_id", generated);
        setSessionId(generated);
      }
    } catch {
      setSessionId(`sess-${Math.random().toString(36).substring(2, 9)}`);
    }
  }, []);

  const cancelRunMutation = useMutation(api.runs.cancelRun);

  // 1. Real-Time Query: List of all runs
  const rawRuns = useQuery(api.runs.listRuns);
  const runs = (rawRuns || []) as unknown as RunItem[];

  // Filter runs belonging strictly to the current workspace session
  const sessionRuns = useMemo(() => {
    return runs.filter((r: any) => r.sessionId === sessionId);
  }, [runs, sessionId]);

  // Chronological list of runs in current workspace session (Turn 1, Turn 2, ...)
  const sessionRunsChronological = useMemo(() => {
    return [...sessionRuns].reverse();
  }, [sessionRuns]);

  // Active run selection:
  // - If user explicitly selected a run from history drawer, view that run
  // - Otherwise, select the latest run from the current session
  // - If current session has no runs yet, null (clean fresh workspace canvas!)
  const activeRunId = selectedRunId || (sessionRuns.length > 0 ? sessionRuns[0]._id : null);
  const selectedRun = activeRunId ? (runs.find((r) => r._id === activeRunId) || null) : null;

  // If a run is active, sync activeRepo to its repoUrl
  useEffect(() => {
    if (selectedRun?.repoUrl && selectedRun.repoUrl !== activeRepo) {
      setActiveRepo(selectedRun.repoUrl);
    }
  }, [selectedRun?.repoUrl]);

  // 2. Real-Time Query: Multi-Turn session steps across all runs
  const sessionRunIds = useMemo(() => {
    return sessionRuns.map((r) => r._id as Id<"runs">);
  }, [sessionRuns]);

  const rawSessionSteps = useQuery(
    api.steps.getStepsByRunIds,
    sessionRunIds.length > 0 ? { runIds: sessionRunIds } : "skip"
  );
  const allSessionSteps = (rawSessionSteps || []) as any[];

  // Fallback single run steps query if session has no runs yet
  const rawSteps = useQuery(
    api.steps.getStepsByRun,
    activeRunId ? { runId: activeRunId as Id<"runs"> } : "skip"
  );
  const steps = (rawSteps || []) as any[];

  const combinedSteps = allSessionSteps.length > 0 ? allSessionSteps : steps;

  // Submit Prompt Handler (Continuous Multi-Turn)
  const handlePromptSubmit = async (promptText: string) => {
    setIsSubmitting(true);
    const backendUrl = process.env.NEXT_PUBLIC_BACKEND_URL || "http://127.0.0.1:8000";

    try {
      const res = await fetch(`${backendUrl}/api/tasks`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          repo_path_or_url: activeRepo.trim(),
          task_description: promptText.trim(),
          target_type: selectedRun?.targetType || "software",
          max_attempts: 3,
          background: true,
          session_id: sessionId,
        }),
      });

      if (!res.ok) {
        const err = await res.json();
        throw new Error(err.detail || "Failed to launch autonomous task.");
      }

      const data = await res.json();
      if (data.convex_run_id) {
        setSelectedRunId(data.convex_run_id);
      }
    } catch (err: any) {
      console.error("Task submission error:", err);
      alert(err.message || "Failed to execute prompt.");
    } finally {
      setIsSubmitting(false);
    }
  };

  // Stop / Cancel active execution immediately
  const handleStopTask = async () => {
    const backendUrl = process.env.NEXT_PUBLIC_BACKEND_URL || "http://127.0.0.1:8000";
    const targetRun = selectedRun || sessionRuns.find((r: any) => r.status === "RUNNING");
    const runId = targetRun?._id;

    try {
      // 1. Immediately update Convex status to CANCELLED for reactive UI feedback
      if (runId) {
        await cancelRunMutation({ runId: runId as Id<"runs"> });
      }

      // 2. Call backend to halt execution thread and rollback any dirty uncommitted changes
      await fetch(`${backendUrl}/api/tasks/stop`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          convex_run_id: runId,
          session_id: sessionId,
          repo_path: activeRepo,
        }),
      });
    } catch (err: any) {
      console.error("Task stop error:", err);
    } finally {
      setIsSubmitting(false);
    }
  };

  // Start a fresh new session
  const handleNewSession = () => {
    const newSess = `sess-${Math.random().toString(36).substring(2, 9)}`;
    try {
      sessionStorage.setItem("crewline_session_id", newSess);
    } catch {}
    setSessionId(newSess);
    setSelectedRunId(null);
    setSelectedNodeId(null);
  };

  // Active Node Resolution for Slide-over Inspector
  const activeNodeData = selectedNodeId ? (
    (() => {
      if (selectedNodeId === "node_indexer" || selectedNodeId === "indexer") {
        const idxStep = steps.find((s) => s.nodeName === "codebase_indexer");
        return {
          id: "node_indexer",
          type: "indexer" as const,
          title: "Codebase Intelligence",
          subtitle: "AST & File Tree Exploration",
          status: (idxStep?.status || (selectedRun?.status === "RUNNING" ? "running" : "completed")) as any,
          iconName: "FolderTree",
          colorScheme: "cyan" as const,
          details: idxStep?.details,
          metrics: {
            files: idxStep?.details?.total_files,
            symbols: idxStep?.details?.total_symbols,
          },
        };
      }
      if (selectedNodeId === "node_supervisor" || selectedNodeId === "supervisor") {
        const supStep = steps.find((s) => s.nodeName === "supervisor" || s.nodeName === "planner");
        return {
          id: "node_supervisor",
          type: "supervisor" as const,
          title: "Lead Supervisor",
          subtitle: "Task Decomposition & Fleet Plan",
          status: (supStep?.status || "completed") as any,
          iconName: "Brain",
          colorScheme: "purple" as const,
          details: supStep?.details,
        };
      }
      if (selectedNodeId.startsWith("node_subagent_") || selectedNodeId.startsWith("subagent:")) {
        const subId = selectedNodeId.replace("node_subagent_", "").replace("subagent:", "");
        const subStep = steps.find((s) => s.nodeName === `subagent:${subId}` || s.nodeName === subId);
        return {
          id: selectedNodeId,
          type: "subagent" as const,
          title: subStep?.details?.name || `Sub-Agent: ${subId}`,
          subtitle: `${subStep?.details?.role || "Specialist"} Role`,
          status: (subStep?.status || "completed") as any,
          iconName: "Bot",
          colorScheme: "indigo" as const,
          details: subStep?.details,
        };
      }
      if (selectedNodeId === "node_coder" || selectedNodeId === "coder") {
        const coderStep = steps.find((s) => s.nodeName === "coder");
        return {
          id: "node_coder",
          type: "coder" as const,
          title: "Coder Agent",
          subtitle: "Targeted Unified Git Patch",
          status: (coderStep?.status || (selectedRun?.status === "RUNNING" ? "running" : "completed")) as any,
          iconName: "Code2",
          colorScheme: "blue" as const,
          details: coderStep?.details,
        };
      }
      if (selectedNodeId === "node_reviewer" || selectedNodeId === "reviewer") {
        const revStep = steps.find((s) => s.nodeName === "reviewer");
        return {
          id: "node_reviewer",
          type: "reviewer" as const,
          title: "Security & AST Review",
          subtitle: "Secrets & Vulnerability Scan",
          status: (revStep?.status || "completed") as any,
          iconName: "ShieldCheck",
          colorScheme: "emerald" as const,
          details: revStep?.details,
        };
      }
      if (selectedNodeId === "node_approval" || selectedNodeId === "approval") {
        const appStep = steps.find((s) => s.nodeName === "approval");
        return {
          id: "node_approval",
          type: "approval" as const,
          title: "HITL Risk Gate",
          subtitle: selectedRun?.status === "WAITING_APPROVAL" ? "Approval Required" : "Evaluator Pass",
          status: (selectedRun?.status === "WAITING_APPROVAL" ? "waiting_approval" : "completed") as any,
          iconName: "ShieldAlert",
          colorScheme: "amber" as const,
          details: appStep?.details,
        };
      }
      if (selectedNodeId === "node_tester" || selectedNodeId === "tester") {
        const testStep = steps.find((s) => s.nodeName === "tester");
        return {
          id: "node_tester",
          type: "tester" as const,
          title: selectedRun?.targetType === "esp32" ? "PlatformIO & HIL" : "Docker Sandbox",
          subtitle: "Pytest Runner & Sandbox",
          status: (selectedRun?.status === "SUCCESS" ? "completed" : selectedRun?.status === "FAILED" ? "failed" : "running") as any,
          iconName: "Terminal",
          colorScheme: "slate" as const,
          details: testStep?.details,
        };
      }
      if (selectedNodeId === "node_outcome" || selectedNodeId === "outcome" || selectedNodeId.includes("outcome")) {
        return {
          id: "node_outcome",
          type: "outcome" as const,
          title: selectedRun?.status === "SUCCESS" ? "Passed (Verified)" : "Halted",
          subtitle: "Execution Outcome",
          status: (selectedRun?.status === "SUCCESS" ? "completed" : "failed") as any,
          iconName: "CheckCircle2",
          colorScheme: "emerald" as const,
          details: { status: selectedRun?.status },
        };
      }
      if (selectedNodeId.includes("convergence")) {
        const convStep = steps.find((s) => s.nodeName === "fleet_convergence");
        return {
          id: selectedNodeId,
          type: "convergence" as const,
          title: "Fleet Convergence Join",
          subtitle: "Parallel Streams Unified",
          status: (convStep?.status || "completed") as any,
          iconName: "GitMerge",
          colorScheme: "indigo" as const,
          details: convStep?.details,
        };
      }
      return null;
    })()
  ) : null;

  const isRunning = isSubmitting || selectedRun?.status === "RUNNING" || selectedRun?.status === "PENDING";
  const turnCount = sessionRuns.length > 0 ? sessionRuns.length : (isSubmitting ? 1 : 0);

  return (
    <div className="h-screen w-screen flex flex-col bg-slate-50 overflow-hidden font-sans relative">
      {/* 1. Top Workspace Header (Persistent Project & Session Context) */}
      <WorkspaceHeader
        activeRepo={activeRepo}
        sessionId={sessionId}
        turnCount={turnCount}
        activeStatus={selectedRun?.status}
        totalRuns={runs.length}
        onOpenHistory={() => setIsHistoryDrawerOpen(true)}
        onNewSession={handleNewSession}
        onOpenCodebaseExplorer={() => setIsCodebaseExplorerOpen(true)}
        onStop={handleStopTask}
      />

      {/* 2. Main Visual Canvas Area */}
      <div className="flex-1 w-full h-full relative pt-12 pb-32">
        {selectedRun ? (
          <WorkflowCanvas
            run={selectedRun}
            runs={sessionRunsChronological.length > 0 ? sessionRunsChronological : [selectedRun]}
            steps={combinedSteps}
            selectedNodeId={selectedNodeId}
            onSelectNode={(nodeId, nodeData) => {
              setSelectedNodeId(nodeId);
              if (nodeData) setSelectedNodeData(nodeData);
            }}
            activeRepo={activeRepo}
            sessionId={sessionId}
          />
        ) : isSubmitting ? (
          <div className="w-full h-full flex flex-col items-center justify-center p-8 text-center text-slate-500 n8n-canvas-bg">
            <div className="w-14 h-14 rounded-2xl bg-white border border-slate-200/90 shadow-sm flex items-center justify-center mb-4">
              <Loader2 className="w-7 h-7 text-blue-600 animate-spin" />
            </div>
            <h2 className="text-xl font-bold text-slate-800 mb-1.5">
              Initializing Autonomous Fleet...
            </h2>
            <p className="text-xs text-slate-500 max-w-md mb-6 leading-relaxed">
              Setting up Turn 1 in <span className="font-mono text-blue-600">{activeRepo}</span>. Exploring codebase and preparing task execution graph.
            </p>
          </div>
        ) : (
          <div className="w-full h-full flex flex-col items-center justify-center p-8 text-center text-slate-500 n8n-canvas-bg">
            <div className="w-14 h-14 rounded-2xl bg-white border border-slate-200/90 shadow-sm flex items-center justify-center mb-4">
              <Sparkles className="w-7 h-7 text-blue-600" />
            </div>
            <h2 className="text-xl font-bold text-slate-800 mb-1.5">
              Workspace Ready: <span className="font-mono text-blue-600">{activeRepo}</span>
            </h2>
            <p className="text-xs text-slate-500 max-w-md mb-6 leading-relaxed">
              Type your task in the command bar below to begin. Crewline will explore the codebase, spawn agents, and continuously work in this repository.
            </p>
          </div>
        )}
      </div>

      {/* 3. Permanent Bottom Command Bar (Claude / Cursor Style Multi-Turn) */}
      <PersistentCommandBar
        activeRepo={activeRepo}
        onChangeRepo={(newRepo) => {
          setActiveRepo(newRepo);
          handleNewSession();
        }}
        isRunning={isRunning}
        activeStatus={selectedRun?.status}
        turnCount={turnCount}
        onSubmitPrompt={handlePromptSubmit}
        onStop={handleStopTask}
      />

      {/* 4. Slide-Over Node Inspector Drawer */}
      <NodeInspectorDrawer
        node={selectedNodeData || activeNodeData}
        run={selectedRun}
        onClose={() => {
          setSelectedNodeId(null);
          setSelectedNodeData(null);
        }}
      />

      {/* 5. Slide-Over Runs & Turns History Drawer */}
      {isHistoryDrawerOpen && (
        <div className="fixed inset-0 z-50 flex justify-end bg-black/40 backdrop-blur-xs animate-in fade-in duration-150">
          <div className="w-80 sm:w-96 bg-white border-l border-slate-200 h-full shadow-2xl flex flex-col animate-in slide-in-from-right duration-200">
            <div className="px-5 py-4 border-b border-slate-200 flex items-center justify-between bg-slate-50">
              <div className="flex items-center gap-2">
                <History className="w-4 h-4 text-blue-600" />
                <h3 className="font-bold text-slate-800 text-sm">Turns & History</h3>
                <span className="px-2 py-0.5 rounded-full bg-slate-200 text-slate-700 text-[11px] font-bold">
                  {runs.length}
                </span>
              </div>
              <button
                onClick={() => setIsHistoryDrawerOpen(false)}
                className="p-1 rounded-lg hover:bg-slate-200 text-slate-400 hover:text-slate-700 transition-colors cursor-pointer"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="flex-1 overflow-y-auto">
              <RunList
                runs={runs}
                selectedRunId={activeRunId}
                onSelectRun={(id) => {
                  setSelectedRunId(id);
                  setIsHistoryDrawerOpen(false);
                  setSelectedNodeId(null);
                }}
              />
            </div>
          </div>
        </div>
      )}

      {/* 6. Slide-Over Interactive Codebase Explorer Drawer */}
      <CodebaseExplorerDrawer
        isOpen={isCodebaseExplorerOpen}
        onClose={() => setIsCodebaseExplorerOpen(false)}
        activeRepo={activeRepo}
      />
    </div>
  );
}
