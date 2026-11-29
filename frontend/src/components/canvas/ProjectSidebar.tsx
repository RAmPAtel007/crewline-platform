"use client";

import React, { useState, useMemo } from "react";
import {
  Plus,
  FolderCode,
  Folder,
  Trash2,
  ChevronLeft,
  ChevronRight,
  Search,
  Sparkles,
  Clock,
  Layers,
  Bot,
  PanelLeftClose,
  PanelLeft,
  Check,
} from "lucide-react";
import { LogoMark } from "@/components/ui/Logo";

export interface ProjectItem {
  _id?: string;
  name: string;
  repoPath: string;
  sessionId: string;
  description?: string;
  targetType?: "software" | "esp32";
  createdAt: string;
  updatedAt: string;
  turnCount?: number;
  /** A chat with runs that was never saved as a project; saved on its next prompt. */
  unsaved?: boolean;
}

interface ProjectSidebarProps {
  isOpen: boolean;
  onToggle: () => void;
  projects: ProjectItem[];
  activeProjectId: string | null;
  activeSessionId: string;
  onSelectProject: (project: ProjectItem) => void;
  onOpenNewProject: () => void;
  onDeleteProject: (project: ProjectItem) => Promise<void> | void;
}

export function ProjectSidebar({
  isOpen,
  onToggle,
  projects,
  activeProjectId,
  activeSessionId,
  onSelectProject,
  onOpenNewProject,
  onDeleteProject,
}: ProjectSidebarProps) {
  const [searchQuery, setSearchQuery] = useState("");
  const [deletingId, setDeletingId] = useState<string | null>(null);

  const filteredProjects = useMemo(() => {
    if (!searchQuery.trim()) return projects;
    const q = searchQuery.toLowerCase();
    return projects.filter(
      (p) =>
        p.name.toLowerCase().includes(q) ||
        p.repoPath.toLowerCase().includes(q) ||
        (p.description && p.description.toLowerCase().includes(q))
    );
  }, [projects, searchQuery]);

  const handleDelete = async (e: React.MouseEvent, p: ProjectItem) => {
    e.stopPropagation();
    if (confirm(`Are you sure you want to delete project "${p.name}" and its chat history?`)) {
      setDeletingId(p.sessionId);
      try {
        await onDeleteProject(p);
      } finally {
        setDeletingId(null);
      }
    }
  };

  return (
    <>
      {/* Mobile Backdrop when sidebar is open */}
      {isOpen && (
        <div
          onClick={onToggle}
          aria-hidden="true"
          className="fixed inset-0 z-35 bg-slate-950/50 backdrop-blur-xs animate-in fade-in duration-200 md:hidden"
        />
      )}

      {/* Main Sidebar Panel */}
      <aside
        aria-label="Projects"
        className={`fixed bottom-0 left-0 top-0 z-40 flex w-72 flex-col border-r border-white/[0.06] bg-gradient-to-b from-slate-900 to-slate-950 text-slate-200 shadow-2xl shadow-black/30 transition-transform duration-300 ease-out-expo md:shadow-none ${
          isOpen ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        {/* 1. Header & Brand */}
        <div className="flex h-14 items-center justify-between border-b border-white/[0.06] px-4">
          <div className="flex items-center gap-2.5">
            <LogoMark size="sm" />
            <div className="leading-tight">
              <span className="block font-display text-sm font-bold tracking-tight text-white">Crewline</span>
              <span className="font-mono text-[10px] text-slate-500">Project workspaces</span>
            </div>
          </div>

          <button
            onClick={onToggle}
            title="Close sidebar"
            aria-label="Close sidebar"
            className="flex h-8 w-8 items-center justify-center rounded-lg text-slate-400 transition-colors hover:bg-white/5 hover:text-white"
          >
            <PanelLeftClose className="h-4 w-4" />
          </button>
        </div>

        {/* 2. New Project Action Button (ChatGPT Style) */}
        <div className="p-3">
          <button
            onClick={onOpenNewProject}
            className="btn-shine group flex w-full items-center gap-2 rounded-xl bg-gradient-to-r from-indigo-500 to-violet-500 px-3.5 py-2.5 text-sm font-semibold text-white shadow-lg shadow-indigo-500/20 transition-transform duration-200 hover:-translate-y-px"
          >
            <Plus className="h-4 w-4 transition-transform duration-300 group-hover:rotate-90" />
            New project
          </button>
        </div>

        {/* 3. Search Filter */}
        {projects.length > 3 && (
          <div className="px-3 pb-2">
            <div className="relative">
              <Search className="w-3.5 h-3.5 text-slate-500 absolute left-3 top-2.5" />
              <input
                type="text"
                placeholder="Search projects..."
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                className="w-full pl-8 pr-3 py-1.5 rounded-lg bg-white/[0.04] border border-white/10 text-xs text-slate-200 placeholder:text-slate-500 focus:outline-hidden focus:border-indigo-400 transition-colors"
              />
            </div>
          </div>
        )}

        {/* 4. Project List (ChatGPT Style) */}
        <div className="flex-1 overflow-y-auto px-2 py-1 space-y-1 scrollbar-thin scrollbar-thumb-slate-800">
          <div className="px-2.5 py-1.5 text-[11px] font-semibold text-slate-400 uppercase tracking-wider">
            Your Projects ({projects.length})
          </div>

          {filteredProjects.length === 0 ? (
            <div className="p-6 text-center text-slate-500">
              <FolderCode className="w-8 h-8 mx-auto mb-2 opacity-40 text-slate-400" />
              <p className="text-xs font-medium">No projects found</p>
              <p className="text-[11px] text-slate-500 mt-0.5">
                Click &quot;New Project&quot; above to create your first workspace.
              </p>
            </div>
          ) : (
            filteredProjects.map((proj, index) => {
              const isActive =
                (proj._id && proj._id === activeProjectId) ||
                proj.sessionId === activeSessionId;

              return (
                <div
                  key={proj.sessionId || proj._id}
                  role="button"
                  tabIndex={0}
                  onClick={() => onSelectProject(proj)}
                  onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && (e.preventDefault(), onSelectProject(proj))}
                  style={{ animationDelay: `${Math.min(index, 8) * 35}ms` }}
                  className={`group relative flex cursor-pointer items-center justify-between rounded-xl border p-2.5 text-left transition-all duration-200 animate-in fade-in slide-in-from-left-2 fill-mode-both ${
                    isActive
                      ? "border-indigo-400/30 bg-indigo-500/10 font-medium text-white"
                      : "border-transparent text-slate-300 hover:bg-white/[0.04] hover:text-white"
                  }`}
                >
                  {isActive && <span className="absolute -left-2 top-1/2 h-6 w-1 -translate-y-1/2 rounded-r-full bg-indigo-400" />}
                  <div className="flex items-start gap-2.5 min-w-0 flex-1">
                    <div
                      className={`w-7 h-7 rounded-lg flex items-center justify-center shrink-0 mt-0.5 ${
                        isActive
                          ? "bg-indigo-500/20 text-indigo-300 border border-indigo-400/30"
                          : "bg-white/[0.04] text-slate-400 group-hover:text-slate-200"
                      }`}
                    >
                      <FolderCode className="w-3.5 h-3.5" />
                    </div>

                    <div className="min-w-0 flex-1">
                      <div className="flex items-center gap-1.5">
                        <span className="text-xs font-semibold truncate block">
                          {proj.name}
                        </span>
                        {proj.unsaved && (
                          <span
                            className="shrink-0 rounded border border-amber-400/30 bg-amber-400/10 px-1 text-[9px] font-semibold uppercase tracking-wide text-amber-300"
                            title="Chat not saved as a project yet. Sending a prompt here saves it."
                          >
                            Chat
                          </span>
                        )}
                        {isActive && (
                          <span className="w-1.5 h-1.5 rounded-full bg-indigo-400 shrink-0" />
                        )}
                      </div>

                      <div className="flex items-center gap-1.5 mt-0.5 text-[10px] text-slate-400 truncate">
                        <span className="font-mono text-slate-400 truncate max-w-[130px]">
                          {proj.repoPath}
                        </span>
                        {proj.turnCount !== undefined && proj.turnCount > 0 && (
                          <>
                            <span>•</span>
                            <span className="text-indigo-300">
                              {proj.turnCount} turn{proj.turnCount === 1 ? "" : "s"}
                            </span>
                          </>
                        )}
                      </div>
                    </div>
                  </div>

                  {/* Actions: Delete Button (unsaved chats have no project to delete) */}
                  {!proj.unsaved && <button
                    onClick={(e) => handleDelete(e, proj)}
                    disabled={deletingId === proj.sessionId}
                    title="Delete Project"
                    aria-label={`Delete project ${proj.name}`}
                    className="ml-1 shrink-0 cursor-pointer rounded-md p-1.5 text-slate-500 opacity-100 transition-all hover:bg-rose-500/20 hover:text-rose-400 focus-visible:opacity-100 md:opacity-0 md:group-hover:opacity-100"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>}
                </div>
              );
            })
          )}
        </div>

        {/* 5. Footer */}
        <div className="p-3 border-t border-white/[0.06] bg-black/20 text-[11px] text-slate-400 flex items-center justify-between">
          <div className="flex items-center gap-1.5 truncate">
            <span className="w-2 h-2 rounded-full bg-emerald-500 shrink-0" />
            <span className="truncate">Autonomous Agent Storage</span>
          </div>
          <span className="text-[10px] text-slate-400 font-mono">v0.1</span>
        </div>
      </aside>
    </>
  );
}
