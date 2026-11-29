"use client";

import React, { useState } from "react";
import {
  AlertTriangle,
  Ban,
  Check,
  CheckCircle2,
  Copy,
  Cpu,
  Download,
  FileText,
  Globe,
  MessageSquareText,
  ShieldCheck,
  XCircle,
} from "lucide-react";
import { CanvasNodeData } from "./types";

/** Type-specific panels for the newer pipeline steps: guardrail, research, review and report. */
export function NodeInsights({ node }: { node: CanvasNodeData }) {
  if (node.type === "guardrail") return <GuardrailPanel details={node.details} />;
  if (node.type === "research") return <ResearchPanel details={node.details} />;
  if (node.type === "approval") return <ReviewHistoryPanel details={node.details} />;
  if (node.type === "outcome") return <ReportPanel details={node.details} turnNumber={node.turnNumber} />;
  return null;
}

function Card({ title, icon, children }: { title: string; icon: React.ReactNode; children: React.ReactNode }) {
  return (
    <div className="space-y-2.5 rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
      <div className="flex items-center gap-2 text-[10px] font-bold uppercase tracking-wider text-slate-500">
        {icon}
        {title}
      </div>
      {children}
    </div>
  );
}

function GuardrailPanel({ details }: { details: any }) {
  if (!details) return null;
  const allowed = details.allowed !== false;
  return (
    <Card title="Input guardrail" icon={<ShieldCheck className="h-3.5 w-3.5" />}>
      <div
        className={`flex items-start gap-2 rounded-lg border p-2.5 text-[11.5px] font-medium ${
          allowed ? "border-emerald-200 bg-emerald-50 text-emerald-800" : "border-rose-200 bg-rose-50 text-rose-800"
        }`}
      >
        {allowed ? <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" /> : <Ban className="mt-0.5 h-4 w-4 shrink-0" />}
        <span>
          {allowed ? "Request allowed." : details.reason || "Request blocked."}{" "}
          <span className="font-mono text-[10.5px] opacity-70">({details.method === "rules+llm" ? "rules + Gemini" : "rules"})</span>
        </span>
      </div>
      <ul className="space-y-1.5">
        {(details.checks || []).map((c: any, i: number) => (
          <li key={i} className="flex items-start gap-2 text-[11.5px] leading-relaxed text-slate-700">
            {c.passed ? (
              <Check className="mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-600" />
            ) : c.severity === "warning" ? (
              <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-600" />
            ) : (
              <XCircle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-rose-600" />
            )}
            <span>
              <span className="font-semibold text-slate-800">{c.name}:</span> {c.message}
            </span>
          </li>
        ))}
      </ul>
    </Card>
  );
}

function ResearchPanel({ details }: { details: any }) {
  if (!details) return null;
  const calls: any[] = details.tool_calls || [];
  return (
    <Card title="MCP research" icon={<Globe className="h-3.5 w-3.5" />}>
      {details.error && <p className="text-[11.5px] text-rose-700">{details.error}</p>}
      {calls.length > 0 && (
        <ul className="space-y-1.5">
          {calls.map((c, i) => (
            <li key={i} className="rounded-lg border border-slate-200 bg-slate-50 p-2.5">
              <div className="flex items-center justify-between gap-2 font-mono text-[11px]">
                <span className="truncate font-semibold text-slate-800">
                  {c.tool}
                  {c.server && <span className="font-normal text-slate-400"> @ {c.server}</span>}
                </span>
                <span className={c.ok ? "text-emerald-600" : "text-rose-600"}>{c.ok ? "ok" : "failed"}</span>
              </div>
              <p className="mt-1 truncate font-mono text-[10.5px] text-slate-500">{c.args}</p>
              {c.result_preview && <p className="mt-1 line-clamp-3 text-[11px] text-slate-600">{c.result_preview}</p>}
            </li>
          ))}
        </ul>
      )}
      {details.brief && (
        <div className="space-y-1">
          <span className="text-[11px] font-bold text-slate-700">Brief passed to the coder</span>
          <p className="whitespace-pre-wrap rounded-lg border border-sky-200 bg-sky-50/60 p-2.5 text-[11.5px] leading-relaxed text-slate-700">
            {details.brief}
          </p>
        </div>
      )}
      {Object.keys(details.server_errors || {}).length > 0 && (
        <p className="text-[11px] text-amber-700">
          Unavailable servers: {Object.keys(details.server_errors).join(", ")}
        </p>
      )}
    </Card>
  );
}

function ReviewHistoryPanel({ details }: { details: any }) {
  const fromSteps: any[] = details?.feedback_rounds || [];
  const fromGate: any[] = details?.feedback_history || [];
  const rounds = fromSteps.length >= fromGate.length ? fromSteps : fromGate;
  if (!rounds.length) return null;
  return (
    <Card title="Change requests" icon={<MessageSquareText className="h-3.5 w-3.5" />}>
      <ol className="space-y-1.5">
        {rounds.map((r, i) => (
          <li key={i} className="rounded-lg border border-slate-200 bg-slate-50 p-2.5 text-[11.5px] text-slate-700">
            <span className="mr-1.5 font-mono text-[10.5px] font-bold text-indigo-600">Round {r.round ?? i + 1}</span>
            {r.feedback}
          </li>
        ))}
      </ol>
    </Card>
  );
}

function ReportPanel({ details, turnNumber }: { details: any; turnNumber?: number }) {
  const [copied, setCopied] = useState(false);
  const report: string | undefined = details?.report;
  const usage = details?.usage;
  if (!report && !usage) return null;

  const copy = async () => {
    if (!report) return;
    try {
      await navigator.clipboard.writeText(report);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      /* clipboard can be blocked; the report is still visible below */
    }
  };

  const download = () => {
    if (!report) return;
    const url = URL.createObjectURL(new Blob([report], { type: "text/markdown;charset=utf-8" }));
    const a = document.createElement("a");
    a.href = url;
    a.download = `crewline-turn-${turnNumber ?? 1}-report.md`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <Card title="Run report" icon={<FileText className="h-3.5 w-3.5" />}>
      {usage && (
        <div className="grid grid-cols-3 gap-2">
          <Stat label="LLM calls" value={usage.llm_calls ?? 0} />
          <Stat label="Tokens" value={(usage.total_tokens ?? 0).toLocaleString()} />
          <Stat label="Budget" value={usage.llm_call_budget ? `${usage.llm_call_budget}` : "∞"} warn={usage.budget_exhausted} />
        </div>
      )}
      {report && (
        <>
          <div className="flex gap-2">
            <button
              type="button"
              onClick={copy}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-[11.5px] font-semibold text-slate-700 transition-colors hover:bg-slate-50"
            >
              {copied ? <Check className="h-3.5 w-3.5 text-emerald-600" /> : <Copy className="h-3.5 w-3.5" />}
              {copied ? "Copied" : "Copy markdown"}
            </button>
            <button
              type="button"
              onClick={download}
              className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-2.5 py-1.5 text-[11.5px] font-semibold text-white transition-colors hover:bg-indigo-500"
            >
              <Download className="h-3.5 w-3.5" />
              Download .md
            </button>
          </div>
          <pre className="max-h-[360px] overflow-auto whitespace-pre-wrap [overflow-wrap:anywhere] rounded-lg border border-slate-200 bg-slate-50 p-3 font-mono text-[10.5px] leading-relaxed text-slate-700">
            {report}
          </pre>
        </>
      )}
    </Card>
  );
}

function Stat({ label, value, warn }: { label: string; value: React.ReactNode; warn?: boolean }) {
  return (
    <div className={`rounded-lg border p-2 ${warn ? "border-rose-200 bg-rose-50" : "border-slate-200 bg-slate-50"}`}>
      <span className="flex items-center gap-1 text-[9.5px] font-bold uppercase tracking-wider text-slate-500">
        <Cpu className="h-3 w-3" />
        {label}
      </span>
      <span className={`mt-0.5 block font-mono text-sm font-bold ${warn ? "text-rose-700" : "text-slate-800"}`}>{value}</span>
    </div>
  );
}
