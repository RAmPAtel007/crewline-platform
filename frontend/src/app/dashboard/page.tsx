"use client";

import { useState, useEffect, useMemo, useCallback } from "react";
import { useQuery, useMutation } from "convex/react";
import { api } from "convex/_generated/api";
import type { Id } from "convex/_generated/dataModel";

import { RunList } from "@/components/RunList";
import type { RunItem } from "@/components/RunList";
import { WorkflowCanvas } from "@/components/canvas/WorkflowCanvas";
import { WorkspaceHeader } from "@/components/canvas/WorkspaceHeader";
import { PersistentCommandBar } from "@/components/canvas/PersistentCommandBar";
import { NodeInspectorDrawer } from "@/components/canvas/NodeInspectorDrawer";
import { CodebaseExplorerDrawer } from "@/components/canvas/CodebaseExplorerDrawer";
import { ProjectSidebar, type ProjectItem } from "@/components/canvas/ProjectSidebar";
import { NewProjectModal } from "@/components/canvas/NewProjectModal";
import { useAuth } from "@/context/AuthContext";
import { X, History, Sparkles, FolderCode, Loader2, Plus, ArrowRight } from "lucide-react";

export default function DashboardPage() {
  const { user, logout } = useAuth();

  const [activeRepo, setActiveRepo] = useState<string>("toy_repos/math_calculator");
  const [sessionId, setSessionId] = useState<string>("sess-default");
  const [activeProjectId, setActiveProjectId] = useState<string | null>(null);
  // Closed by default so phones don't open on a full-screen sidebar; opened on desktop below.
  const [isSidebarOpen, setIsSidebarOpen] = useState<boolean>(false);
  const [isNewProjectModalOpen, setIsNewProjectModalOpen] = useState<boolean>(false);
  const [selectedRunId, setSelectedRunId] = useState<string | null>(null);
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);
  const [selectedNodeData, setSelectedNodeData] = useState<any>(null);
  const [isHistoryDrawerOpen, setIsHistoryDrawerOpen] = useState<boolean>(false);
  const [isCodebaseExplorerOpen, setIsCodebaseExplorerOpen] = useState<boolean>(false);
  const [isSubmitting, setIsSubmitting] = useState<boolean>(false);
  const [localProjects, setLocalProjects] = useState<ProjectItem[]>([]);

  // Convex Mutations & Queries for Projects & Runs
  const cancelRunMutation = useMutation(api.runs.cancelRun);
  const createProjectMutation = useMutation(api.projects.createProject);
  const deleteProjectMutation = useMutation(api.projects.deleteProject);
  const touchProjectMutation = useMutation(api.projects.touchProject);

  // User-scoped project listing: Users strictly see only their own projects
  const rawProjects = useQuery(
    api.projects.listProjects,
    user ? { userId: user._id as Id<"users"> } : {}
  );

  // Synchronize Convex projects with local cache and state, partitioned per user
  const cacheKey = user ? `crewline_projects_cache_${user._id}` : "crewline_projects_cache_guest";

  useEffect(() => {
    try {
      const cached = localStorage.getItem(cacheKey);
      if (cached) {
        setLocalProjects(JSON.parse(cached));
      } else {
        setLocalProjects([]);
      }
    } catch {}
  }, [cacheKey]);

  useEffect(() => {
    if (rawProjects && Array.isArray(rawProjects)) {
      setLocalProjects(rawProjects as unknown as ProjectItem[]);
      try {
        localStorage.setItem(cacheKey, JSON.stringify(rawProjects));
      } catch {}
    }
  }, [rawProjects, cacheKey]);

  // Show the projects sidebar by default only on screens wide enough to keep it beside the canvas.
  useEffect(() => {
    if (window.matchMedia("(min-width: 768px)").matches) setIsSidebarOpen(true);
  }, []);

  // Initial load: Check if user has an active project or prompt for project name
  useEffect(() => {
    try {
      const hasInit = localStorage.getItem("crewline_has_initialized");
      const savedProjectId = localStorage.getItem("crewline_active_project_id");
      const savedSession = sessionStorage.getItem("crewline_session_id");

      if (savedSession) {
        setSessionId(savedSession);
      } else {
        const generated = `sess-${Math.random().toString(36).substring(2, 9)}`;
        sessionStorage.setItem("crewline_session_id", generated);
        setSessionId(generated);
      }

      if (savedProjectId) {
        setActiveProjectId(savedProjectId);
      }

      // If user is completely new (no initialized marker), pop up the project setup modal initially!
      if (!hasInit) {
        setIsNewProjectModalOpen(true);
        localStorage.setItem("crewline_has_initialized", "true");
      }
    } catch {
      const generated = `sess-${Math.random().toString(36).substring(2, 9)}`;
      setSessionId(generated);
    }
  }, []);

  // 1. Real-Time Query: List of all runs (scoped to active user)
  const rawRuns = useQuery(
    api.runs.listRuns,
    user ? { userId: user._id as Id<"users"> } : {}
  );
  const runs = (rawRuns || []) as unknown as RunItem[];

  // Active Project resolution
  const activeProject = useMemo(() => {
    return (
      localProjects.find(
        (p) => (p._id && p._id === activeProjectId) || p.sessionId === sessionId
      ) || null
    );
  }, [localProjects, activeProjectId, sessionId]);

  // Combined projects list with live turn counts from runs
  const projectsWithCounts = useMemo(() => {
    return localProjects.map((p) => {
      const pRuns = runs.filter((r: any) => r.sessionId === p.sessionId);
      return {
        ...p,
        turnCount: pRuns.length,
      };
    });
  }, [localProjects, runs]);

  // Filter runs belonging strictly to the current workspace session
  const sessionRuns = useMemo(() => {
    return runs.filter((r: any) => r.sessionId === sessionId);
  }, [runs, sessionId]);

  // Chronological list of runs in current workspace session (Turn 1, Turn 2, ...)
  const sessionRunsChronological = useMemo(() => {
    return [...sessionRuns].reverse();
  }, [sessionRuns]);

  // Active run selection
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

  // Project Creation Handler
  const handleCreateProject = async (
    name: string,
    repoPath: string,
    targetType: "software" | "esp32"
  ) => {
    const newSession = `sess-${Math.random().toString(36).substring(2, 9)}`;
    const now = new Date().toISOString();

    try {
      const projId = await createProjectMutation({
        name,
        repoPath,
        sessionId: newSession,
        targetType,
        userId: user ? (user._id as Id<"users">) : undefined,
      });

      const newProjItem: ProjectItem = {
        _id: projId as string,
        name,
        repoPath,
        sessionId: newSession,
        targetType,
        createdAt: now,
        updatedAt: now,
        turnCount: 0,
      };

      const updated = [newProjItem, ...localProjects];
      setLocalProjects(updated);
      try {
        localStorage.setItem(cacheKey, JSON.stringify(updated));
      } catch {}
      setActiveProjectId(projId as string);
      setSessionId(newSession);
      setActiveRepo(repoPath);
      setSelectedRunId(null);
      setSelectedNodeId(null);

      localStorage.setItem("crewline_active_project_id", projId as string);
      sessionStorage.setItem("crewline_session_id", newSession);
    } catch (err) {
      // Fallback local storage creation if Convex is offline
      const fallbackId = `proj-${Math.random().toString(36).substring(2, 9)}`;
      const newProjItem: ProjectItem = {
        _id: fallbackId,
        name,
        repoPath,
        sessionId: newSession,
        targetType,
        createdAt: now,
        updatedAt: now,
        turnCount: 0,
      };

      const updated = [newProjItem, ...localProjects];
      setLocalProjects(updated);
      localStorage.setItem(cacheKey, JSON.stringify(updated));
      setActiveProjectId(fallbackId);
      setSessionId(newSession);
      setActiveRepo(repoPath);
      setSelectedRunId(null);
      setSelectedNodeId(null);

      localStorage.setItem("crewline_active_project_id", fallbackId);
      sessionStorage.setItem("crewline_session_id", newSession);
    }
  };

  // Project Selection Handler
  const handleSelectProject = (project: ProjectItem) => {
    setActiveProjectId(project._id || project.sessionId);
    setSessionId(project.sessionId);
    setActiveRepo(project.repoPath);
    setSelectedRunId(null);
    setSelectedNodeId(null);
    // On phones the sidebar covers the canvas; close it once a project is picked.
    if (!window.matchMedia("(min-width: 768px)").matches) setIsSidebarOpen(false);

    try {
      if (project._id) localStorage.setItem("crewline_active_project_id", project._id);
      sessionStorage.setItem("crewline_session_id", project.sessionId);
    } catch {}
  };

  // Delete Project Handler
  const handleDeleteProject = async (project: ProjectItem) => {
    if (project._id) {
      try {
        await deleteProjectMutation({
          projectId: project._id as Id<"projects">,
          userId: user ? (user._id as Id<"users">) : undefined,
        });
      } catch {}
    }

    const updated = localProjects.filter(
      (p) => p.sessionId !== project.sessionId && p._id !== project._id
    );
    setLocalProjects(updated);
    try {
      localStorage.setItem(cacheKey, JSON.stringify(updated));
    } catch {}

    // If active project was deleted, switch to the next available or start fresh
    if (activeProjectId === project._id || sessionId === project.sessionId) {
      if (updated.length > 0) {
        handleSelectProject(updated[0]);
      } else {
        handleNewSession();
      }
    }
  };

  // Submit Prompt Handler (Continuous Multi-Turn)
  const handlePromptSubmit = async (promptText: string) => {
    setIsSubmitting(true);
    const backendUrl = process.env.NEXT_PUBLIC_BACKEND_URL || "http://127.0.0.1:8000";

    try {
      // Touch project in Convex to update timestamp and description
      try {
        await touchProjectMutation({
          sessionId,
          description: promptText.slice(0, 120),
        });
      } catch {}

      const res = await fetch(`${backendUrl}/api/tasks`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          repo_path_or_url: activeRepo.trim(),
          task_description: promptText.trim(),
          target_type: activeProject?.targetType || selectedRun?.targetType || "software",
          max_attempts: 3,
          background: true,
          session_id: sessionId,
          user_id: user?._id,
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
    <div className="relative flex h-[100dvh] w-full overflow-hidden bg-slate-50 font-sans">
      {/* 0. ChatGPT-Style Project Sidebar */}
      <ProjectSidebar
        isOpen={isSidebarOpen}
        onToggle={() => setIsSidebarOpen((prev) => !prev)}
        projects={projectsWithCounts}
        activeProjectId={activeProjectId}
        activeSessionId={sessionId}
        onSelectProject={handleSelectProject}
        onOpenNewProject={() => setIsNewProjectModalOpen(true)}
        onDeleteProject={handleDeleteProject}
      />

      {/* Main Canvas & Work Area */}
      <div
        className={`relative flex h-full min-w-0 flex-1 flex-col transition-[margin] duration-300 ease-out-expo ${
          isSidebarOpen ? "md:ml-72" : "ml-0"
        }`}
      >
        {/* 1. Top Workspace Header (Persistent Project & Session Context) */}
        <WorkspaceHeader
          activeRepo={activeRepo}
          sessionId={sessionId}
          turnCount={turnCount}
          activeStatus={selectedRun?.status}
          totalRuns={runs.length}
          projectName={activeProject?.name}
          isSidebarOpen={isSidebarOpen}
          user={user}
          onLogout={logout}
          onToggleSidebar={() => setIsSidebarOpen((prev) => !prev)}
          onOpenNewProject={() => setIsNewProjectModalOpen(true)}
          onOpenHistory={() => setIsHistoryDrawerOpen(true)}
          onNewSession={handleNewSession}
          onOpenCodebaseExplorer={() => setIsCodebaseExplorerOpen(true)}
          onStop={handleStopTask}
        />

        {/* 2. Main Visual Canvas Area */}
        {/* Bottom padding reserves the height of the floating prompt bar */}
        <div className="relative h-full w-full flex-1 pb-[184px] pt-14 sm:pb-[200px]">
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
                Setting up Turn 1 for <span className="font-semibold text-slate-800">{activeProject?.name || "Project"}</span> in{" "}
                <span className="font-mono text-blue-600">{activeRepo}</span>. Exploring codebase and preparing task execution graph.
              </p>
            </div>
          ) : (
            <div className="w-full h-full flex flex-col items-center justify-center p-8 text-center text-slate-500 n8n-canvas-bg">
              <div className="w-14 h-14 rounded-2xl bg-white border border-slate-200/90 shadow-sm flex items-center justify-center mb-4">
                <Sparkles className="w-7 h-7 text-blue-600" />
              </div>
              <h2 className="text-xl font-bold text-slate-800 mb-1.5">
                {activeProject ? activeProject.name : "Workspace Ready"}
              </h2>
              <p className="text-xs text-slate-500 max-w-md mb-2 leading-relaxed">
                Directory: <span className="font-mono text-blue-600 font-semibold">{activeRepo}</span>
              </p>
              <p className="text-xs text-slate-500 max-w-md mb-6 leading-relaxed">
                Type your instructions in the command bar below to begin. Crewline will explore the codebase, spawn specialized agent tracks, and execute verified changes.
              </p>
              <button
                onClick={() => setIsNewProjectModalOpen(true)}
                className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-white hover:bg-slate-50 border border-slate-200 text-slate-700 text-xs font-semibold shadow-xs transition-colors cursor-pointer"
              >
                <Plus className="w-3.5 h-3.5 text-blue-600" />
                <span>Switch or Create Project</span>
              </button>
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

      {/* 7. New Project Modal Dialog */}
      <NewProjectModal
        isOpen={isNewProjectModalOpen}
        onClose={() => setIsNewProjectModalOpen(false)}
        onCreateProject={handleCreateProject}
        defaultRepo={activeRepo}
      />
    </div>
  );
}
