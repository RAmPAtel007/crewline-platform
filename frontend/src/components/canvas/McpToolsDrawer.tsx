"use client";

import React, { useCallback, useEffect, useState } from "react";
import { AlertTriangle, CheckCircle2, CircleSlash, Loader2, Plug, RefreshCw, Wrench, X } from "lucide-react";

interface McpTool {
  name: string;
  description: string;
}

interface McpServer {
  name: string;
  transport: string;
  description: string;
  enabled: boolean;
  research: boolean;
  target: string;
  status: "ok" | "error" | "unavailable" | "disabled";
  error: string | null;
  tools: McpTool[];
}

interface McpListing {
  enabled: boolean;
  config: string;
  servers_configured: number;
  servers_usable: number;
  servers: McpServer[];
}

const STATUS_STYLE: Record<McpServer["status"], { label: string; className: string; icon: React.ReactNode }> = {
  ok: { label: "Connected", className: "border-emerald-200 bg-emerald-50 text-emerald-700", icon: <CheckCircle2 className="h-3.5 w-3.5" /> },
  error: { label: "Error", className: "border-rose-200 bg-rose-50 text-rose-700", icon: <AlertTriangle className="h-3.5 w-3.5" /> },
  unavailable: { label: "Not configured", className: "border-amber-200 bg-amber-50 text-amber-700", icon: <AlertTriangle className="h-3.5 w-3.5" /> },
  disabled: { label: "Off", className: "border-slate-200 bg-slate-100 text-slate-500", icon: <CircleSlash className="h-3.5 w-3.5" /> },
};

/** Lists the MCP servers the research agent can use, with their health and tools. */
export function McpToolsDrawer({ isOpen, onClose }: { isOpen: boolean; onClose: () => void }) {
  const [data, setData] = useState<McpListing | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async (refresh: boolean) => {
    setLoading(true);
    setError(null);
    const backendUrl = process.env.NEXT_PUBLIC_BACKEND_URL || "http://127.0.0.1:8000";
    try {
      const res = await fetch(`${backendUrl}/api/mcp/servers${refresh ? "?refresh=true" : ""}`);
      if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail || `HTTP ${res.status}`);
      setData(await res.json());
    } catch (e: any) {
      setError(e?.message?.includes("fetch") ? "The Crewline backend is not reachable." : e?.message || "Could not load MCP servers.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (isOpen && !data) load(false);
  }, [isOpen, data, load]);

  useEffect(() => {
    if (!isOpen) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [isOpen, onClose]);

  if (!isOpen) return null;

  return (
    <>
      <div className="fixed inset-0 z-40 bg-slate-900/20 backdrop-blur-[1px] animate-in fade-in duration-200" onClick={onClose} />
      <aside
        role="dialog"
        aria-label="MCP tools"
        className="fixed bottom-0 right-0 top-0 z-50 flex w-full flex-col border-l border-slate-200 bg-white shadow-2xl animate-in slide-in-from-right duration-200 sm:w-[460px]"
      >
        <div className="flex items-center justify-between border-b border-slate-200 bg-slate-50/70 px-5 py-4">
          <div className="flex items-center gap-3">
            <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-sky-500 to-indigo-600 text-white shadow-sm">
              <Plug className="h-5 w-5" />
            </span>
            <div>
              <h3 className="font-display text-sm font-bold text-slate-900">MCP tools</h3>
              <p className="text-xs text-slate-500">
                {data ? `${data.servers_usable} of ${data.servers_configured} servers usable` : "Model Context Protocol servers"}
              </p>
            </div>
          </div>
          <div className="flex items-center gap-1">
            <button
              type="button"
              onClick={() => load(true)}
              disabled={loading}
              title="Check servers again"
              aria-label="Check servers again"
              className="rounded-lg p-2 text-slate-500 transition-colors hover:bg-slate-200/70 hover:text-slate-800 disabled:opacity-50"
            >
              <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
            </button>
            <button
              type="button"
              onClick={onClose}
              aria-label="Close"
              className="rounded-lg p-2 text-slate-400 transition-colors hover:bg-slate-200/70 hover:text-slate-700"
            >
              <X className="h-5 w-5" />
            </button>
          </div>
        </div>

        <div className="flex-1 space-y-3 overflow-y-auto p-5 text-xs">
          <p className="leading-relaxed text-slate-600">
            Before the coder runs, the research agent can use these tools to look up docs and facts. Servers are
            listed in <code className="rounded bg-slate-100 px-1 font-mono text-[11px]">backend/mcp_servers.json</code>; keys
            go in <code className="rounded bg-slate-100 px-1 font-mono text-[11px]">backend/.env</code>.
          </p>

          {error && (
            <div className="flex items-start gap-2 rounded-xl border border-rose-200 bg-rose-50 p-3 text-rose-700">
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
              {error}
            </div>
          )}

          {loading && !data && (
            <div className="flex items-center gap-2 p-6 text-slate-500">
              <Loader2 className="h-4 w-4 animate-spin" /> Checking servers…
            </div>
          )}

          {data && !data.enabled && (
            <div className="rounded-xl border border-slate-200 bg-slate-50 p-3 text-slate-600">MCP is turned off (MCP_ENABLED=false).</div>
          )}

          {data?.servers.map((s) => {
            const st = STATUS_STYLE[s.status];
            return (
              <div key={s.name} className="space-y-2 rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-[13px] font-bold text-slate-900">{s.name}</span>
                      <span className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[10px] text-slate-500">{s.transport}</span>
                      {!s.research && (
                        <span className="rounded bg-violet-50 px-1.5 py-0.5 text-[10px] font-medium text-violet-700" title="Listed, but not offered to the research agent">
                          not for research
                        </span>
                      )}
                    </div>
                    {s.description && <p className="mt-1 leading-relaxed text-slate-600">{s.description}</p>}
                  </div>
                  <span className={`inline-flex shrink-0 items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-semibold ${st.className}`}>
                    {st.icon}
                    {st.label}
                  </span>
                </div>
                {s.error && s.status !== "disabled" && <p className="text-[11px] text-slate-500">{s.error}</p>}
                {s.tools.length > 0 && (
                  <ul className="space-y-1 border-t border-slate-100 pt-2">
                    {s.tools.map((t) => (
                      <li key={t.name} className="flex items-start gap-2">
                        <Wrench className="mt-0.5 h-3 w-3 shrink-0 text-indigo-500" />
                        <span>
                          <span className="font-mono text-[11px] font-semibold text-slate-800">{t.name}</span>
                          {t.description && <span className="text-slate-500"> — {t.description}</span>}
                        </span>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            );
          })}
        </div>
      </aside>
    </>
  );
}
