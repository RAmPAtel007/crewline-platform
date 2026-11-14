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
          className="fixed inset-0 z-35 bg-black/30 backdrop-blur-xs md:hidden"
        />
      )}

      {/* Main Sidebar Panel */}
      <aside
        className={`fixed top-0 bottom-0 left-0 z-40 bg-slate-900 text-slate-200 border-r border-slate-800 flex flex-col transition-all duration-300 ease-in-out ${
          isOpen ? "w-72 sm:w-80 translate-x-0" : "-translate-x-full md:translate-x-0 md:w-0 md:border-r-0 overflow-hidden"
        }`}
      >
        {/* 1. Header & Brand */}
        <div className="p-4 border-b border-slate-800/80 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-xl bg-gradient-to-tr from-blue-500 to-indigo-600 flex items-center justify-center text-white shadow-md shadow-blue-500/20">
              <Sparkles className="w-4 h-4" />
            </div>
            <div>
              <span className="font-bold text-white text-sm tracking-tight block">
                Crewline
              </span>
              <span className="text-[10px] text-slate-400 font-mono">
                Project Workspaces
              </span>
            </div>
          </div>

          <button
            onClick={onToggle}
            title="Collapse Sidebar"
            className="p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-slate-800 transition-colors cursor-pointer"
          >
            <PanelLeftClose className="w-4 h-4" />
          </button>
        </div>

        {/* 2. New Project Action Button (ChatGPT Style) */}
        <div className="p-3">
          <button
            onClick={onOpenNewProject}
            className="w-full flex items-center justify-between px-3.5 py-2.5 rounded-xl bg-blue-600 hover:bg-blue-500 text-white text-xs font-semibold shadow-md shadow-blue-600/20 transition-all cursor-pointer group"
          >
            <div className="flex items-center gap-2">
              <Plus className="w-4 h-4 transition-transform group-hover:rotate-90 duration-200" />
              <span>New Project</span>
            </div>
            <span className="text-[10px] px-1.5 py-0.5 rounded bg-blue-700/60 font-mono text-blue-200">
              +
            </span>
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
                className="w-full pl-8 pr-3 py-1.5 rounded-lg bg-slate-800/70 border border-slate-700/60 text-xs text-slate-200 placeholder:text-slate-500 focus:outline-hidden focus:border-blue-500 transition-colors"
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
            filteredProjects.map((proj) => {
              const isActive =
                (proj._id && proj._id === activeProjectId) ||
                proj.sessionId === activeSessionId;

              return (
                <div
                  key={proj.sessionId || proj._id}
                  onClick={() => onSelectProject(proj)}
                  className={`group relative flex items-center justify-between p-2.5 rounded-xl text-left transition-all cursor-pointer ${
                    isActive
                      ? "bg-slate-800 text-white font-medium border border-blue-500/40 shadow-xs"
                      : "text-slate-300 hover:bg-slate-800/60 hover:text-white border border-transparent"
                  }`}
                >
                  <div className="flex items-start gap-2.5 min-w-0 flex-1">
                    <div
                      className={`w-7 h-7 rounded-lg flex items-center justify-center shrink-0 mt-0.5 ${
                        isActive
                          ? "bg-blue-600/30 text-blue-400 border border-blue-500/30"
                          : "bg-slate-800 text-slate-400 group-hover:text-slate-200"
                      }`}
                    >
                      <FolderCode className="w-3.5 h-3.5" />
                    </div>

                    <div className="min-w-0 flex-1">
                      <div className="flex items-center gap-1.5">
                        <span className="text-xs font-semibold truncate block">
                          {proj.name}
                        </span>
                        {isActive && (
                          <span className="w-1.5 h-1.5 rounded-full bg-blue-400 shrink-0" />
                        )}
                      </div>

                      <div className="flex items-center gap-1.5 mt-0.5 text-[10px] text-slate-400 truncate">
                        <span className="font-mono text-slate-400 truncate max-w-[130px]">
                          {proj.repoPath}
                        </span>
                        {proj.turnCount !== undefined && proj.turnCount > 0 && (
                          <>
                            <span>•</span>
                            <span className="text-blue-400">
                              {proj.turnCount} turn{proj.turnCount === 1 ? "" : "s"}
                            </span>
                          </>
                        )}
                      </div>
                    </div>
                  </div>

                  {/* Actions: Delete Button */}
                  <button
                    onClick={(e) => handleDelete(e, proj)}
                    disabled={deletingId === proj.sessionId}
                    title="Delete Project"
                    className="opacity-0 group-hover:opacity-100 p-1 rounded-md hover:bg-rose-500/20 text-slate-500 hover:text-rose-400 transition-all shrink-0 cursor-pointer ml-1"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              );
            })
          )}
        </div>

        {/* 5. Footer */}
        <div className="p-3 border-t border-slate-800/80 bg-slate-950/40 text-[11px] text-slate-400 flex items-center justify-between">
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
