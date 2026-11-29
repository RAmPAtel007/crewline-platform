"use client";

import React, { useEffect, useRef, useState } from "react";
import Link from "next/link";
import {
  CheckCircle2,
  Clock,
  FolderCode,
  FolderTree,
  History,
  Hourglass,
  LogOut,
  MoreHorizontal,
  PanelLeft,
  Plug,
  Plus,
  RotateCcw,
  Square,
  User,
  XCircle,
} from "lucide-react";
import { LogoMark } from "@/components/ui/Logo";

interface WorkspaceHeaderProps {
  activeRepo: string;
  sessionId: string;
  turnCount: number;
  activeStatus?: string;
  totalRuns: number;
  projectName?: string;
  isSidebarOpen?: boolean;
  user?: { name: string; email: string; avatarUrl?: string } | null;
  onLogout?: () => void;
  onToggleSidebar?: () => void;
  onOpenNewProject?: () => void;
  onOpenHistory: () => void;
  onNewSession: () => void;
  onOpenCodebaseExplorer: () => void;
  onOpenMcpTools?: () => void;
  onStop?: () => void;
}

const STATUS: Record<string, { label: string; short: string; className: string; icon: React.ReactNode }> = {
  RUNNING: {
    label: "Running",
    short: "Running",
    className: "border-indigo-200 bg-indigo-50 text-indigo-700",
    icon: (
      <span className="relative flex h-2 w-2">
        <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-indigo-400 opacity-75" />
        <span className="relative inline-flex h-2 w-2 rounded-full bg-indigo-500" />
      </span>
    ),
  },
  PENDING: {
    label: "Queued",
    short: "Queued",
    className: "border-sky-200 bg-sky-50 text-sky-700",
    icon: <Hourglass className="h-3.5 w-3.5 animate-pulse" />,
  },
  WAITING_APPROVAL: {
    label: "Approval needed",
    short: "Approve",
    className: "border-amber-300 bg-amber-50 text-amber-800 animate-pulse",
    icon: <Clock className="h-3.5 w-3.5" />,
  },
  SUCCESS: {
    label: "Turn verified",
    short: "Verified",
    className: "border-emerald-200 bg-emerald-50 text-emerald-700",
    icon: <CheckCircle2 className="h-3.5 w-3.5" />,
  },
  FAILED: {
    label: "Turn failed",
    short: "Failed",
    className: "border-rose-200 bg-rose-50 text-rose-700",
    icon: <XCircle className="h-3.5 w-3.5" />,
  },
  CANCELLED: {
    label: "Stopped",
    short: "Stopped",
    className: "border-slate-200 bg-slate-100 text-slate-600",
    icon: <Square className="h-3 w-3 fill-current" />,
  },
  ROLLED_BACK: {
    label: "Rolled back",
    short: "Rolled back",
    className: "border-slate-200 bg-slate-100 text-slate-600",
    icon: <RotateCcw className="h-3.5 w-3.5" />,
  },
};

const READY = {
  label: "Ready",
  short: "Ready",
  className: "border-slate-200 bg-white text-slate-600",
  icon: <span className="h-2 w-2 rounded-full bg-emerald-500" />,
};

function IconButton({
  onClick,
  title,
  children,
  tone = "default",
}: {
  onClick?: () => void;
  title: string;
  children: React.ReactNode;
  tone?: "default" | "primary";
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      title={title}
      className={`inline-flex h-9 items-center gap-1.5 rounded-xl border px-3 text-[13px] font-medium transition-all duration-200 hover:-translate-y-px active:translate-y-0 ${
        tone === "primary"
          ? "border-indigo-200 bg-indigo-50 text-indigo-700 hover:border-indigo-300 hover:bg-indigo-100"
          : "border-slate-200 bg-white text-slate-700 hover:border-slate-300 hover:bg-slate-50"
      }`}
    >
      {children}
    </button>
  );
}

export function WorkspaceHeader({
  activeRepo,
  sessionId,
  turnCount,
  activeStatus,
  totalRuns,
  projectName,
  isSidebarOpen,
  user,
  onLogout,
  onToggleSidebar,
  onOpenNewProject,
  onOpenHistory,
  onNewSession,
  onOpenCodebaseExplorer,
  onOpenMcpTools,
  onStop,
}: WorkspaceHeaderProps) {
  const [menuOpen, setMenuOpen] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);
  const status = (activeStatus && STATUS[activeStatus]) || READY;
  const canStop = !!onStop && (activeStatus === "RUNNING" || activeStatus === "PENDING");
  // The open sidebar takes 288px, so text labels need one breakpoint more room.
  const label = isSidebarOpen ? "hidden 2xl:inline" : "hidden xl:inline";

  useEffect(() => {
    if (!menuOpen) return;
    const onDown = (e: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) setMenuOpen(false);
    };
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setMenuOpen(false);
    document.addEventListener("mousedown", onDown);
    window.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDown);
      window.removeEventListener("keydown", onKey);
    };
  }, [menuOpen]);

  const menuItem = (label: string, icon: React.ReactNode, onClick?: () => void, extra?: React.ReactNode) => (
    <button
      type="button"
      onClick={() => {
        setMenuOpen(false);
        onClick?.();
      }}
      className="flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-left text-sm text-slate-700 transition-colors hover:bg-slate-100"
    >
      <span className="text-slate-400">{icon}</span>
      <span className="flex-1">{label}</span>
      {extra}
    </button>
  );

  return (
    <header className="absolute inset-x-0 top-0 z-30 border-b border-slate-200/80 bg-white/80 backdrop-blur-xl">
      <div className="flex h-14 items-center gap-2 px-3 sm:gap-3 sm:px-4 lg:px-5">
        {/* Left: sidebar toggle, brand, workspace */}
        {onToggleSidebar && (
          <button
            type="button"
            onClick={onToggleSidebar}
            title="Toggle projects sidebar"
            aria-label="Toggle projects sidebar"
            className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-slate-200 bg-white text-slate-500 transition-colors hover:bg-slate-50 hover:text-slate-900"
          >
            <PanelLeft className="h-4 w-4" />
          </button>
        )}

        {/* The open sidebar already shows the brand */}
        {!isSidebarOpen && (
          <>
            <Link href="/" className="group hidden shrink-0 items-center gap-2 sm:flex" title="Back to the home page">
              <LogoMark size="sm" className="transition-transform duration-300 ease-out-expo group-hover:rotate-6" />
            </Link>
            <div className="hidden h-5 w-px shrink-0 bg-slate-200 sm:block" />
          </>
        )}

        <div className="flex min-w-0 flex-1 items-center gap-2">
          {projectName && (
            <span className={`${label} min-w-0 max-w-[160px] shrink truncate font-display text-sm font-bold text-slate-900`}>{projectName}</span>
          )}
          <button
            type="button"
            onClick={onOpenCodebaseExplorer}
            title="Open the codebase explorer"
            className="inline-flex min-w-[96px] max-w-[280px] items-center gap-1.5 rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-xs font-medium text-slate-700 transition-colors hover:border-indigo-300 hover:bg-indigo-50/60"
          >
            <FolderCode className="h-3.5 w-3.5 shrink-0 text-indigo-500" />
            <span className="truncate font-mono text-[11.5px]">{activeRepo}</span>
          </button>
          <span
            suppressHydrationWarning
            className="hidden shrink-0 rounded-full border border-slate-200 bg-white px-2 py-0.5 font-mono text-[11px] text-slate-500 2xl:inline-flex"
          >
            #{sessionId ? sessionId.replace("sess-", "").slice(0, 6) : "……"} · turn {turnCount}
          </span>
        </div>

        {/* Right: status, stop, actions */}
        <div className="flex shrink-0 items-center gap-1.5 sm:gap-2">
          <span
            key={activeStatus || "ready"}
            className={`inline-flex h-8 items-center gap-1.5 rounded-full border px-2.5 text-xs font-semibold animate-in fade-in zoom-in-95 duration-300 ${status.className}`}
          >
            {status.icon}
            <span className="hidden lg:inline">{status.label}</span>
            <span className="sr-only lg:hidden">{status.short}</span>
          </span>

          {canStop && (
            <button
              type="button"
              onClick={onStop}
              title="Stop the running task"
              className="inline-flex h-8 items-center gap-1.5 rounded-full border border-rose-200 bg-rose-50 px-2.5 text-xs font-semibold text-rose-700 transition-colors animate-in fade-in zoom-in-95 duration-300 hover:bg-rose-100"
            >
              <Square className="h-3 w-3 fill-current" />
              <span className="hidden sm:inline">Stop</span>
            </button>
          )}

          {/* Desktop actions */}
          <div className={isSidebarOpen ? "hidden items-center gap-2 lg:flex" : "hidden items-center gap-2 md:flex"}>
            <IconButton onClick={onOpenCodebaseExplorer} title="Browse files, symbols and search">
              <FolderTree className="h-4 w-4 text-indigo-500" />
              <span className={label}>Codebase</span>
            </IconButton>
            {onOpenMcpTools && (
              <IconButton onClick={onOpenMcpTools} title="MCP tools for the research agent">
                <Plug className="h-4 w-4 text-sky-500" />
                <span className="hidden 2xl:inline">Tools</span>
              </IconButton>
            )}
            <IconButton onClick={onOpenHistory} title="Turn history">
              <History className="h-4 w-4 text-slate-500" />
              <span className={label}>Turns</span>
              <span className="rounded-full bg-slate-100 px-1.5 text-[11px] font-bold text-slate-600">{totalRuns}</span>
            </IconButton>
            {onOpenNewProject && (
              <IconButton onClick={onOpenNewProject} title="Create a new project" tone="primary">
                <Plus className="h-4 w-4" />
                <span className={label}>New project</span>
              </IconButton>
            )}
            <IconButton onClick={onNewSession} title="Start a new chat (saved as its own project when you send the first prompt)">
              <RotateCcw className="h-4 w-4 text-slate-500" />
              <span className="hidden 2xl:inline">New chat</span>
            </IconButton>

            {user ? (
              <div className="flex items-center gap-1 border-l border-slate-200 pl-2">
                <span
                  className="flex h-8 w-8 items-center justify-center overflow-hidden rounded-xl bg-gradient-to-br from-indigo-500 to-violet-600 text-xs font-bold text-white"
                  title={user.email}
                >
                  {user.avatarUrl ? (
                    // eslint-disable-next-line @next/next/no-img-element
                    <img src={user.avatarUrl} alt={user.name} className="h-full w-full object-cover" />
                  ) : (
                    user.name.charAt(0).toUpperCase()
                  )}
                </span>
                {onLogout && (
                  <button
                    type="button"
                    onClick={onLogout}
                    title="Sign out"
                    aria-label="Sign out"
                    className="inline-flex h-8 w-8 items-center justify-center rounded-lg text-slate-400 transition-colors hover:bg-rose-50 hover:text-rose-600"
                  >
                    <LogOut className="h-4 w-4" />
                  </button>
                )}
              </div>
            ) : (
              <Link
                href="/login"
                className="inline-flex h-9 items-center gap-1.5 rounded-xl bg-slate-900 px-3 text-[13px] font-semibold text-white transition-colors hover:bg-slate-800"
              >
                <User className="h-4 w-4" />
                Sign in
              </Link>
            )}
          </div>

          {/* Mobile menu */}
          <div ref={menuRef} className={isSidebarOpen ? "relative lg:hidden" : "relative md:hidden"}>
            <button
              type="button"
              onClick={() => setMenuOpen((o) => !o)}
              aria-expanded={menuOpen}
              aria-label="More actions"
              className="inline-flex h-9 w-9 items-center justify-center rounded-xl border border-slate-200 bg-white text-slate-600 transition-colors hover:bg-slate-50"
            >
              <MoreHorizontal className="h-4 w-4" />
            </button>
            {menuOpen && (
              <div className="absolute right-0 top-11 w-60 origin-top-right rounded-2xl border border-slate-200 bg-white p-1.5 shadow-xl shadow-slate-900/10 animate-in fade-in zoom-in-95 slide-in-from-top-1 duration-150">
                {menuItem("Codebase", <FolderTree className="h-4 w-4" />, onOpenCodebaseExplorer)}
                {onOpenMcpTools && menuItem("MCP tools", <Plug className="h-4 w-4" />, onOpenMcpTools)}
                {menuItem(
                  "Turn history",
                  <History className="h-4 w-4" />,
                  onOpenHistory,
                  <span className="rounded-full bg-slate-100 px-1.5 text-[11px] font-bold text-slate-600">{totalRuns}</span>
                )}
                {onOpenNewProject && menuItem("New project", <Plus className="h-4 w-4" />, onOpenNewProject)}
                {menuItem("New chat", <RotateCcw className="h-4 w-4" />, onNewSession)}
                <div className="my-1 h-px bg-slate-100" />
                {user ? (
                  <>
                    <div className="truncate px-3 py-1.5 text-xs text-slate-400">{user.email}</div>
                    {onLogout && menuItem("Sign out", <LogOut className="h-4 w-4" />, onLogout)}
                  </>
                ) : (
                  <Link
                    href="/login"
                    className="flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-semibold text-slate-900 hover:bg-slate-100"
                  >
                    <User className="h-4 w-4 text-slate-400" /> Sign in
                  </Link>
                )}
              </div>
            )}
          </div>
        </div>
      </div>
    </header>
  );
}
