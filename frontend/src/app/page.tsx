"use client";

import { useState } from "react";
import { useQuery } from "convex/react";
import { api } from "convex/_generated/api";
import { Id } from "convex/_generated/dataModel";

import { RunList } from "@/components/RunList";
import type { RunItem } from "@/components/RunList";
import { WorkflowCanvas } from "@/components/canvas/WorkflowCanvas";
import { CenterPromptHero } from "@/components/canvas/CenterPromptHero";
import { NodeInspectorDrawer } from "@/components/canvas/NodeInspectorDrawer";
import { X, History } from "lucide-react";

export default function DashboardPage() {
  const [selectedRunId, setSelectedRunId] = useState<string | null>(null);
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);
  const [isComposingNewTask, setIsComposingNewTask] = useState<boolean>(false);
  const [isHistoryDrawerOpen, setIsHistoryDrawerOpen] = useState<boolean>(false);

  // 1. Real-Time Query: List of all runs
  const rawRuns = useQuery(api.runs.listRuns);
  const runs = (rawRuns || []) as unknown as RunItem[];

  // Select active run (or first run if none selected and not composing new)
  const activeRunId = selectedRunId || (runs.length > 0 && !isComposingNewTask ? runs[0]._id : null);
  const selectedRun = runs.find((r) => r._id === activeRunId) || (runs.length > 0 && !isComposingNewTask ? runs[0] : null);

  // 2. Real-Time Query: Step telemetry for the active run
  const rawSteps = useQuery(
    api.steps.getStepsByRun,
    activeRunId ? { runId: activeRunId as Id<"runs"> } : "skip"
  );
  const steps = (rawSteps || []) as any[];

  // Launch Task handler
  const handleLaunchTask = async (
    taskDescription: string,
    repoPath: string,
    targetType: "software" | "esp32",
    maxAttempts: number
  ) => {
    const backendUrl = process.env.NEXT_PUBLIC_BACKEND_URL || "http://127.0.0.1:8000";

    const res = await fetch(`${backendUrl}/api/tasks`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        repo_path_or_url: repoPath.trim(),
        task_description: taskDescription.trim(),
        target_type: targetType,
        max_attempts: Number(maxAttempts),
        background: true,
      }),
    });

    if (!res.ok) {
      const err = await res.json();
      throw new Error(err.detail || "Failed to launch autonomous task.");
    }

    const data = await res.json();
    setIsComposingNewTask(false);
    if (data.convex_run_id) {
      setSelectedRunId(data.convex_run_id);
    }
  };

  // Find active node object for the inspector drawer
  const activeNodeData = selectedNodeId ? (
    // Look up in steps or synthesize from run
    (() => {
      // Return a placeholder or the selected node from canvas
      const step = steps.find((s) => s.nodeName === selectedNodeId || `node_${s.nodeName}` === selectedNodeId);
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
      if (selectedNodeId === "node_outcome" || selectedNodeId === "outcome") {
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
      return null;
    })()
  ) : null;

  const isDocked = Boolean(selectedRun && !isComposingNewTask);

  return (
    <div className="h-screen w-screen flex flex-col bg-slate-50 overflow-hidden font-sans relative">
      {/* 1. Header / Center Prompt (Animates smoothly between Center & Top) */}
      <CenterPromptHero
        isDocked={isDocked}
        activeTaskDescription={selectedRun?.taskDescription}
        activeRepoUrl={selectedRun?.repoUrl}
        activeStatus={selectedRun?.status}
        attempts={selectedRun?.attempts}
        maxAttempts={selectedRun?.maxAttempts}
        totalRuns={runs.length}
        onLaunchTask={handleLaunchTask}
        onNewTaskClick={() => {
          setIsComposingNewTask(true);
          setSelectedNodeId(null);
        }}
        onOpenHistory={() => setIsHistoryDrawerOpen(true)}
      />

      {/* 2. Main n8n Workflow Canvas */}
      <div className="flex-1 w-full h-full relative pt-12">
        <WorkflowCanvas
          run={selectedRun}
          steps={steps}
          selectedNodeId={selectedNodeId}
          onSelectNode={(nodeId) => setSelectedNodeId(nodeId)}
        />
      </div>

      {/* 3. Slide-Over Node Inspector Drawer */}
      <NodeInspectorDrawer
        node={activeNodeData}
        run={selectedRun}
        onClose={() => setSelectedNodeId(null)}
      />

      {/* 4. Slide-Over Run History Drawer */}
      {isHistoryDrawerOpen && (
        <div className="fixed inset-0 z-50 flex justify-end bg-black/40 backdrop-blur-xs animate-in fade-in duration-150">
          <div className="w-80 sm:w-96 bg-white border-l border-slate-200 h-full shadow-2xl flex flex-col animate-in slide-in-from-right duration-200">
            <div className="px-5 py-4 border-b border-slate-200 flex items-center justify-between bg-slate-50">
              <div className="flex items-center gap-2">
                <History className="w-4 h-4 text-blue-600" />
                <h3 className="font-bold text-slate-800 text-sm">Task Run History</h3>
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
                  setIsComposingNewTask(false);
                  setIsHistoryDrawerOpen(false);
                  setSelectedNodeId(null);
                }}
              />
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
