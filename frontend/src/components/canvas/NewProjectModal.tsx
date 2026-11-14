"use client";

import React, { useState, useEffect } from "react";
import { FolderCode, Plus, Sparkles, X, FolderTree, ArrowRight, Layers } from "lucide-react";

interface NewProjectModalProps {
  isOpen: boolean;
  onClose: () => void;
  onCreateProject: (name: string, repoPath: string, targetType: "software" | "esp32") => Promise<void> | void;
  defaultRepo?: string;
}

export function NewProjectModal({
  isOpen,
  onClose,
  onCreateProject,
  defaultRepo = "toy_repos/math_calculator",
}: NewProjectModalProps) {
  const [name, setName] = useState<string>("");
  const [repoPath, setRepoPath] = useState<string>(defaultRepo);
  const [targetType, setTargetType] = useState<"software" | "esp32">("software");
  const [isSubmitting, setIsSubmitting] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (isOpen) {
      setName("");
      setRepoPath(defaultRepo);
      setError(null);
    }
  }, [isOpen, defaultRepo]);

  if (!isOpen) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim()) {
      setError("Please enter a project name.");
      return;
    }
    if (!repoPath.trim()) {
      setError("Please enter or select a workspace repository path.");
      return;
    }

    try {
      setIsSubmitting(true);
      setError(null);
      await onCreateProject(name.trim(), repoPath.trim(), targetType);
      onClose();
    } catch (err: any) {
      setError(err.message || "Failed to create project");
    } finally {
      setIsSubmitting(false);
    }
  };

  const REPO_SUGGESTIONS = [
    { label: "Math Calculator (Toy Repo)", path: "toy_repos/math_calculator" },
    { label: "Wonders Showcase (New Workspace)", path: "toy_repos/wonders_showcase" },
    { label: "Workspace Root", path: "." },
  ];

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-950/60 backdrop-blur-sm animate-in fade-in duration-150">
      <div 
        className="w-full max-w-lg bg-white rounded-2xl shadow-2xl border border-slate-200 overflow-hidden animate-in zoom-in-95 duration-200"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="px-6 py-5 border-b border-slate-100 flex items-center justify-between bg-gradient-to-r from-blue-50/50 via-indigo-50/30 to-white">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-gradient-to-tr from-blue-600 to-indigo-600 flex items-center justify-center text-white shadow-md shadow-blue-500/20">
              <Sparkles className="w-5 h-5" />
            </div>
            <div>
              <h2 className="text-base font-bold text-slate-900">Create New Project</h2>
              <p className="text-xs text-slate-500">Name your project and select its target directory.</p>
            </div>
          </div>
          <button
            onClick={onClose}
            className="p-1.5 rounded-lg hover:bg-slate-200 text-slate-400 hover:text-slate-700 transition-colors cursor-pointer"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Form Body */}
        <form onSubmit={handleSubmit} className="p-6 space-y-5">
          {error && (
            <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-xs font-medium">
              {error}
            </div>
          )}

          {/* Project Name Input */}
          <div className="space-y-1.5">
            <label className="block text-xs font-bold text-slate-700 uppercase tracking-wider">
              Project Name <span className="text-rose-500">*</span>
            </label>
            <input
              type="text"
              required
              autoFocus
              placeholder="e.g. Wonders of the World & Calculator"
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 bg-white text-slate-900 text-sm placeholder:text-slate-400 focus:outline-hidden focus:ring-2 focus:ring-blue-500 focus:border-transparent transition-all shadow-xs"
            />
            <p className="text-[11px] text-slate-400">
              A recognizable title for your session history in the sidebar.
            </p>
          </div>

          {/* Repository / Directory Path */}
          <div className="space-y-1.5">
            <label className="block text-xs font-bold text-slate-700 uppercase tracking-wider">
              Target Repository / Directory <span className="text-rose-500">*</span>
            </label>
            <div className="relative">
              <FolderCode className="w-4 h-4 text-slate-400 absolute left-3.5 top-3" />
              <input
                type="text"
                required
                placeholder="toy_repos/math_calculator or custom directory"
                value={repoPath}
                onChange={(e) => setRepoPath(e.target.value)}
                className="w-full pl-10 pr-3.5 py-2.5 rounded-xl border border-slate-200 bg-white text-slate-900 text-sm font-mono placeholder:text-slate-400 focus:outline-hidden focus:ring-2 focus:ring-blue-500 focus:border-transparent transition-all shadow-xs"
              />
            </div>

            {/* Quick Suggestions Chips */}
            <div className="flex flex-wrap gap-1.5 pt-1">
              {REPO_SUGGESTIONS.map((sug) => (
                <button
                  type="button"
                  key={sug.path}
                  onClick={() => setRepoPath(sug.path)}
                  className={`text-[11px] px-2.5 py-1 rounded-lg border transition-colors cursor-pointer ${
                    repoPath === sug.path
                      ? "bg-blue-50 border-blue-200 text-blue-700 font-semibold"
                      : "bg-slate-50 border-slate-200 text-slate-600 hover:bg-slate-100"
                  }`}
                >
                  {sug.label}
                </button>
              ))}
            </div>
          </div>

          {/* Target Type Selector */}
          <div className="space-y-1.5">
            <label className="block text-xs font-bold text-slate-700 uppercase tracking-wider">
              Target Platform
            </label>
            <div className="grid grid-cols-2 gap-2">
              <button
                type="button"
                onClick={() => setTargetType("software")}
                className={`flex items-center gap-2 p-3 rounded-xl border text-left transition-all cursor-pointer ${
                  targetType === "software"
                    ? "bg-blue-50/80 border-blue-300 ring-2 ring-blue-500/20 text-blue-900"
                    : "bg-white border-slate-200 text-slate-700 hover:bg-slate-50"
                }`}
              >
                <Layers className={`w-4 h-4 ${targetType === "software" ? "text-blue-600" : "text-slate-400"}`} />
                <div>
                  <div className="text-xs font-bold">Software / Web</div>
                  <div className="text-[10px] text-slate-500">React, Python, HTML/JS, Fullstack</div>
                </div>
              </button>

              <button
                type="button"
                onClick={() => setTargetType("esp32")}
                className={`flex items-center gap-2 p-3 rounded-xl border text-left transition-all cursor-pointer ${
                  targetType === "esp32"
                    ? "bg-blue-50/80 border-blue-300 ring-2 ring-blue-500/20 text-blue-900"
                    : "bg-white border-slate-200 text-slate-700 hover:bg-slate-50"
                }`}
              >
                <FolderTree className={`w-4 h-4 ${targetType === "esp32" ? "text-blue-600" : "text-slate-400"}`} />
                <div>
                  <div className="text-xs font-bold">Hardware / ESP32</div>
                  <div className="text-[10px] text-slate-500">PlatformIO, C++, Firmware</div>
                </div>
              </button>
            </div>
          </div>

          {/* Action Buttons */}
          <div className="pt-2 flex items-center justify-end gap-2.5">
            <button
              type="button"
              onClick={onClose}
              disabled={isSubmitting}
              className="px-4 py-2.5 rounded-xl border border-slate-200 text-slate-600 hover:bg-slate-100 text-xs font-semibold transition-colors cursor-pointer disabled:opacity-50"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={isSubmitting || !name.trim()}
              className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-gradient-to-r from-blue-600 to-indigo-600 hover:from-blue-700 hover:to-indigo-700 text-white text-xs font-bold shadow-md shadow-blue-500/20 transition-all cursor-pointer disabled:opacity-50"
            >
              {isSubmitting ? (
                <>Creating Project...</>
              ) : (
                <>
                  <span>Create Project</span>
                  <ArrowRight className="w-3.5 h-3.5" />
                </>
              )}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
