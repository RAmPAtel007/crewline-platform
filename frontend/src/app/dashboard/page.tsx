"use client";

import React, { useState, useEffect, useMemo, useCallback } from "react";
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
import { McpToolsDrawer } from "@/components/canvas/McpToolsDrawer";
import { ProjectSidebar, type ProjectItem } from "@/components/canvas/ProjectSidebar";
import { NewProjectModal } from "@/components/canvas/NewProjectModal";
import { useAuth } from "@/context/AuthContext";
import { X, History, Sparkles, FolderCode, Loader2, Plus, ArrowRight } from "lucide-react";

/** Short project title from the first prompt of a chat, e.g. "Add An Html Page With A". */
function projectNameFromPrompt(prompt: string, repoPath: string): string {
  const words = prompt.replace(/[^\p{L}\p{N}\s.-]/gu, " ").split(/\s+/).filter(Boolean).slice(0, 6);
  if (words.length) {
    const title = words.map((w) => w.charAt(0).toUpperCase() + w.slice(1)).join(" ");
    return title.length > 42 ? `${title.slice(0, 41)}…` : title;
  }
  const folder = repoPath.split(/[\\/]/).filter(Boolean).pop();
  return folder || "Untitled chat";
}

export default function DashboardPage() {
  const { user, logout } = useAuth();

  const [activeRepo, setActiveRepo] = useState<string>("toy_repos/math_calculator");
  const [sessionId, setSessionId] = useState<string>("sess-default");
  const [activeProjectId, setActiveProjectId] = useState<string | null>(null);
  // True while this tab works in a chat that is not (yet) a saved project: a "New chat",
  // an unsaved chat picked from the sidebar, or a tab that already holds its own chat.
  // While false, the active project's own session is always the one shown.
  const [isDraftChat, setIsDraftChat] = useState<boolean>(false);
  // Closed by default so phones don't open on a full-screen sidebar; opened on desktop below.
  const [isSidebarOpen, setIsSidebarOpen] = useState<boolean>(false);
  const [isNewProjectModalOpen, setIsNewProjectModalOpen] = useState<boolean>(false);
  const [selectedRunId, setSelectedRunId] = useState<string | null>(null);
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);
  const [selectedNodeData, setSelectedNodeData] = useState<any>(null);
  const [isHistoryDrawerOpen, setIsHistoryDrawerOpen] = useState<boolean>(false);
  const [isCodebaseExplorerOpen, setIsCodebaseExplorerOpen] = useState<boolean>(false);
  const [isMcpToolsOpen, setIsMcpToolsOpen] = useState<boolean>(false);
  // Review mode: every generated change waits for approval before it is applied (remembered per browser).
  const [reviewMode, setReviewMode] = useState<boolean>(false);
  const [isSubmitting, setIsSubmitting] = useState<boolean>(false);

  useEffect(() => {
    try {
      setReviewMode(localStorage.getItem("crewline_review_mode") === "1");
    } catch {}
  }, []);

  const toggleReviewMode = useCallback(() => {
    setReviewMode((prev) => {
      const next = !prev;
      try {
        localStorage.setItem("crewline_review_mode", next ? "1" : "0");
      } catch {}
      return next;
    });
  }, []);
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
      } else {
        setIsDraftChat(true);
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

  // Chats whose runs exist but that were never saved as a project (e.g. work started
  // with "New chat" before projects were created automatically). Listed in the sidebar
  // so that work can always be reopened; the next prompt there saves it as a project.
  const unsavedChats = useMemo(() => {
    const projectSessions = new Set(localProjects.map((p) => p.sessionId));
    const bySession = new Map<string, any[]>();
    runs.forEach((r: any) => {
      if (!r.sessionId || projectSessions.has(r.sessionId)) return;
      bySession.set(r.sessionId, [...(bySession.get(r.sessionId) || []), r]);
    });
    return Array.from(bySession.entries()).map(([sid, sRuns]) => {
      const first = sRuns[sRuns.length - 1]; // runs arrive newest first
      return {
        name: projectNameFromPrompt(first.taskDescription || "", first.repoUrl || ""),
        repoPath: first.repoUrl || "",
        sessionId: sid,
        targetType: first.targetType,
        createdAt: first.createdAt,
        updatedAt: sRuns[0].createdAt,
        unsaved: true,
      } as ProjectItem;
    });
  }, [runs, localProjects]);

  // Active Project resolution: the project (or unsaved chat) that owns the current session.
  const activeProject = useMemo(() => {
    const bySession = [...localProjects, ...unsavedChats].find((p) => p.sessionId === sessionId);
    if (bySession) return bySession;
    if (isDraftChat) return null;
    return localProjects.find((p) => p._id && p._id === activeProjectId) || null;
  }, [localProjects, unsavedChats, activeProjectId, sessionId, isDraftChat]);

  // Reopening a saved project shows that project's own chat session, not whatever random
  // session this tab started with (that mismatch hid finished work and showed stale runs).
  useEffect(() => {
    if (isDraftChat || !activeProjectId || rawRuns === undefined) return;
    const proj = localProjects.find((p) => p._id === activeProjectId);
    if (!proj || proj.sessionId === sessionId) return;
    if (runs.some((r: any) => r.sessionId === sessionId)) {
      // This tab already holds its own chat: keep showing it.
      setIsDraftChat(true);
      return;
    }
    setSessionId(proj.sessionId);
    try {
      sessionStorage.setItem("crewline_session_id", proj.sessionId);
    } catch {}
  }, [localProjects, activeProjectId, isDraftChat, rawRuns, sessionId]);

  // Combined projects list with live turn counts from runs
  const projectsWithCounts = useMemo(() => {
    return [...localProjects, ...unsavedChats].map((p) => {
      const pRuns = runs.filter((r: any) => r.sessionId === p.sessionId);
      return {
        ...p,
        turnCount: pRuns.length,
      };
    });
  }, [localProjects, unsavedChats, runs]);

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
      setIsDraftChat(false);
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
      setIsDraftChat(false);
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
    // An unsaved chat has no project id: keep its session as a draft until the next prompt saves it.
    setIsDraftChat(!project._id);
    setActiveProjectId(project._id || null);
    setSessionId(project.sessionId);
    setActiveRepo(project.repoPath);
    setSelectedRunId(null);
    setSelectedNodeId(null);
    // On phones the sidebar covers the canvas; close it once a project is picked.
    if (!window.matchMedia("(min-width: 768px)").matches) setIsSidebarOpen(false);

    try {
      if (project._id) localStorage.setItem("crewline_active_project_id", project._id);
      else localStorage.removeItem("crewline_active_project_id");
      sessionStorage.setItem("crewline_session_id", project.sessionId);
    } catch {}
  };

  // A chat that is not yet a project becomes one when its first prompt is sent, so the
  // work always shows up in the sidebar and reopens with its own runs.
  const ensureProjectForSession = async (promptText: string) => {
    if (localProjects.some((p) => p.sessionId === sessionId)) return;
    const now = new Date().toISOString();
    const targetType = (activeProject?.targetType || "software") as "software" | "esp32";
    const name = activeProject?.name || projectNameFromPrompt(promptText, activeRepo);
    let projId: string;
    try {
      projId = (await createProjectMutation({
        name,
        repoPath: activeRepo.trim(),
        sessionId,
        targetType,
        description: promptText.slice(0, 120),
        userId: user ? (user._id as Id<"users">) : undefined,
      })) as string;
    } catch {
      projId = `proj-${Math.random().toString(36).substring(2, 9)}`; // Convex offline: keep it locally
    }
    const item: ProjectItem = {
      _id: projId,
      name,
      repoPath: activeRepo.trim(),
      sessionId,
      targetType,
      description: promptText.slice(0, 120),
      createdAt: now,
      updatedAt: now,
      turnCount: 0,
    };
    setLocalProjects((prev) => {
      const updated = [item, ...prev.filter((p) => p.sessionId !== sessionId)];
      try {
        localStorage.setItem(cacheKey, JSON.stringify(updated));
      } catch {}
      return updated;
    });
    setIsDraftChat(false);
    setActiveProjectId(projId);
    try {
      localStorage.setItem("crewline_active_project_id", projId);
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
      await ensureProjectForSession(promptText);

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
          require_approval: reviewMode,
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

  // Start a new chat. It becomes its own project when the first prompt is sent.
  const handleNewSession = () => {
    const newSess = `sess-${Math.random().toString(36).substring(2, 9)}`;
    try {
      sessionStorage.setItem("crewline_session_id", newSess);
      localStorage.removeItem("crewline_active_project_id");
    } catch {}
    setIsDraftChat(true);
    setActiveProjectId(null);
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
          onOpenMcpTools={() => setIsMcpToolsOpen(true)}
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
            <div className="n8n-canvas-bg flex h-full w-full flex-col items-center justify-center p-6 text-center">
              <div className="relative mb-6 animate-in fade-in zoom-in-95 duration-500">
                <span className="absolute inset-0 animate-ping-slow rounded-3xl bg-indigo-400/25" />
                <div className="relative flex h-16 w-16 items-center justify-center rounded-3xl bg-gradient-to-br from-indigo-500 to-violet-600 text-white shadow-xl shadow-indigo-500/30">
                  <Loader2 className="h-7 w-7 animate-spin" />
                </div>
              </div>
              <h2 className="font-display text-xl font-bold text-slate-900 animate-in fade-in slide-in-from-bottom-2 duration-500 sm:text-2xl">
                Assembling your agent fleet…
              </h2>
              <p className="mt-2 max-w-md text-sm leading-relaxed text-slate-500 animate-in fade-in slide-in-from-bottom-2 duration-700">
                Setting up turn 1 for <span className="font-semibold text-slate-800">{activeProject?.name || "your project"}</span> in{" "}
                <span className="break-all font-mono text-indigo-600">{activeRepo}</span>: reading the codebase and planning the work.
              </p>
            </div>
          ) : (
            <div className="n8n-canvas-bg flex h-full w-full flex-col items-center justify-center overflow-y-auto p-6 text-center">
              <div className="relative mb-6 animate-in fade-in zoom-in-95 duration-500">
                <div className="absolute -inset-6 rounded-full bg-indigo-400/20 blur-2xl" />
                <div className="relative flex h-16 w-16 animate-float-slow items-center justify-center rounded-3xl bg-gradient-to-br from-sky-400 via-indigo-500 to-violet-600 text-white shadow-xl shadow-indigo-500/30">
                  <Sparkles className="h-7 w-7" />
                </div>
              </div>
              <h2 className="font-display text-2xl font-bold tracking-tight text-slate-900 animate-in fade-in slide-in-from-bottom-2 duration-500 sm:text-3xl">
                {activeProject ? activeProject.name : "Your workspace is ready"}
              </h2>
              <button
                onClick={() => setIsCodebaseExplorerOpen(true)}
                className="mt-3 inline-flex max-w-full items-center gap-1.5 rounded-full border border-slate-200 bg-white px-3 py-1 font-mono text-xs text-slate-600 shadow-xs transition-colors animate-in fade-in duration-700 hover:border-indigo-300 hover:text-indigo-700"
                title="Browse this repository"
              >
                <FolderCode className="h-3.5 w-3.5 shrink-0 text-indigo-500" />
                <span className="truncate">{activeRepo}</span>
              </button>
              <p className="mt-4 max-w-md text-sm leading-relaxed text-slate-500 animate-in fade-in slide-in-from-bottom-2 duration-700">
                Describe what you want in the box below. Crewline reads the codebase, splits the work between specialist agents, and
                verifies every change.
              </p>
              <div className="mt-6 flex flex-wrap items-center justify-center gap-2 text-xs text-slate-500 animate-in fade-in duration-1000">
                {["Plan", "Code", "Test", "Review", "Ship"].map((s, i) => (
                  <React.Fragment key={s}>
                    {i > 0 && <ArrowRight className="h-3 w-3 text-slate-300" />}
                    <span className="rounded-full border border-slate-200 bg-white/80 px-2.5 py-1 font-medium">{s}</span>
                  </React.Fragment>
                ))}
              </div>
              <button
                onClick={() => setIsNewProjectModalOpen(true)}
                className="mt-7 inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2 text-sm font-semibold text-slate-700 shadow-xs transition-all hover:-translate-y-0.5 hover:border-indigo-300 hover:shadow-md"
              >
                <Plus className="h-4 w-4 text-indigo-600" />
                Switch or create project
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
          reviewMode={reviewMode}
          onToggleReviewMode={toggleReviewMode}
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
          <div
            className="fixed inset-0 z-50 flex justify-end bg-slate-950/40 backdrop-blur-xs animate-in fade-in duration-200"
            onClick={(e) => e.target === e.currentTarget && setIsHistoryDrawerOpen(false)}
          >
            <div className="flex h-full w-full flex-col border-l border-slate-200 bg-white shadow-2xl animate-in slide-in-from-right duration-300 ease-out-expo sm:w-96">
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

        {/* 7. MCP servers and tools available to the research agent */}
        <McpToolsDrawer isOpen={isMcpToolsOpen} onClose={() => setIsMcpToolsOpen(false)} />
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
