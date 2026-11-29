"use client";

import React, { useState, useMemo, useEffect, useRef } from "react";
import { useMutation } from "convex/react";
import { api } from "convex/_generated/api";
import { CanvasNodeData, NodeConnection } from "./types";
import { WorkflowNode } from "./WorkflowNode";
import { ConnectorWires } from "./ConnectorWires";
import { ZoomIn, ZoomOut, Maximize2, Sparkles, FolderCode, GitBranch, MoreVertical, RotateCcw } from "lucide-react";
import { RevertConfirmationModal } from "./RevertConfirmationModal";

interface WorkflowCanvasProps {
  run?: any;
  runs?: any[];
  steps?: any[];
  selectedNodeId: string | null;
  onSelectNode: (nodeId: string, nodeData?: CanvasNodeData) => void;
  activeRepo?: string;
  sessionId?: string;
}

interface N8nPalette {
  bg: string;
  border: string;
  headerBg: string;
  headerText: string;
  headerBorder: string;
  dot: string;
}

const N8N_PALETTES: N8nPalette[] = [
  {
    bg: "bg-purple-50/45",
    border: "border-purple-300/80",
    headerBg: "bg-purple-100/90",
    headerText: "text-purple-900",
    headerBorder: "border-purple-200/90",
    dot: "bg-purple-600",
  },
  {
    bg: "bg-amber-50/45",
    border: "border-amber-300/80",
    headerBg: "bg-amber-100/90",
    headerText: "text-amber-900",
    headerBorder: "border-amber-200/90",
    dot: "bg-amber-600",
  },
  {
    bg: "bg-emerald-50/45",
    border: "border-emerald-300/80",
    headerBg: "bg-emerald-100/90",
    headerText: "text-emerald-900",
    headerBorder: "border-emerald-200/90",
    dot: "bg-emerald-600",
  },
  {
    bg: "bg-sky-50/45",
    border: "border-sky-300/80",
    headerBg: "bg-sky-100/90",
    headerText: "text-sky-900",
    headerBorder: "border-sky-200/90",
    dot: "bg-sky-600",
  },
  {
    bg: "bg-rose-50/45",
    border: "border-rose-300/80",
    headerBg: "bg-rose-100/90",
    headerText: "text-rose-900",
    headerBorder: "border-rose-200/90",
    dot: "bg-rose-600",
  },
];

function getShortTaskContext(desc?: string): string {
  if (!desc) return "Task";
  const cleaned = desc.trim();
  const stripped = cleaned
    .replace(/^(please\s+|can\s+you\s+|i\s+want\s+(?:to\s+)?|now\s+)+/i, "")
    .trim();

  if (/next(?:\.js)?\s+(?:app|application|project|base)/i.test(stripped)) {
    return "Next.js App Setup";
  }
  if (/cow/i.test(stripped)) {
    return "Cow Research";
  }
  if (/motor/i.test(stripped)) {
    return "Motor Price Agent";
  }
  if (/delete\s+(?:the\s+)?(?:folder\s+)?([a-zA-Z0-9_\-\.]+)/i.test(stripped)) {
    const match = stripped.match(/delete\s+(?:the\s+)?(?:folder\s+)?([a-zA-Z0-9_\-\.]+)/i);
    return `Delete ${match ? match[1] : "Folder"}`;
  }
  if (/test|unit\s*test/i.test(stripped)) {
    return "Test Suite";
  }
  if (/refactor/i.test(stripped)) {
    return "Code Refactor";
  }

  const words = stripped.split(/\s+/);
  if (words.length <= 3) {
    return words.map((w) => w.charAt(0).toUpperCase() + w.slice(1).toLowerCase()).join(" ");
  }
  const candidate = words
    .slice(0, 3)
    .map((w) => w.charAt(0).toUpperCase() + w.slice(1).toLowerCase())
    .join(" ");
  return candidate.length > 22 ? candidate.slice(0, 20) + "…" : candidate;
}

interface TurnSectionFrame {
  id: string;
  runId: string;
  turnNumber: number;
  taskTitle: string;
  status: "running" | "completed" | "failed" | "waiting_approval" | "rolled_back";
  x: number;
  y: number;
  width: number;
  height: number;
  palette: N8nPalette;
  commitSha?: string;
}

export function WorkflowCanvas({
  run,
  runs = [],
  steps = [],
  selectedNodeId,
  onSelectNode,
  activeRepo,
  sessionId,
}: WorkflowCanvasProps) {
  const [zoom, setZoom] = useState(1);
  const [pan, setPan] = useState({ x: 0, y: 0 });
  const [openMenuTurnId, setOpenMenuTurnId] = useState<string | null>(null);
  const [revertModalTarget, setRevertModalTarget] = useState<TurnSectionFrame | null>(null);
  const [isReverting, setIsReverting] = useState(false);
  const [pruningTurnNumbers, setPruningTurnNumbers] = useState<number[]>([]);
  const containerRef = useRef<HTMLDivElement>(null);

  const revertSessionMutation = useMutation(api.runs.revertSessionToTurn);

  // Normalize all runs in current workspace session (chronological order)
  const displayRuns = useMemo(() => {
    if (runs && runs.length > 0) return runs;
    if (run) return [run];
    return [];
  }, [runs, run]);

  // Dynamically build graph nodes and wires step-by-step across all turns
  const { nodes, connections, nodeRects, turnFrames, canvasWidth, canvasHeight } = useMemo(() => {
    const nodeList: CanvasNodeData[] = [];
    const connList: NodeConnection[] = [];
    const rects: Record<string, { x: number; y: number; width: number; height: number }> = {};
    const frames: TurnSectionFrame[] = [];

    const NODE_WIDTH = 280;
    const NODE_HEIGHT = 110;
    const SUB_SPACING = 310;
    const TURN_GUTTER = 160;

    // Pre-calculate dynamic turn layouts based on subagent counts to prevent horizontal overlap
    let currentLeft = displayRuns.length === 1 ? 420 : 100;
    const turnLayouts = displayRuns.map((r, idx) => {
      const turnSteps = steps.filter((s) => s.runId === r._id);
      const supervisorStep = turnSteps.find(
        (s) => s.nodeName === "supervisor" || s.nodeName === "planner"
      );
      const rawStreams = (r as any).taskStreams || supervisorStep?.details?.task_streams;
      let streamCount = 0;
      if (Array.isArray(rawStreams) && rawStreams.length > 0) {
        streamCount = rawStreams.length;
      } else if (supervisorStep?.details?.subagents?.some((s: any) => s.stream_id)) {
        const sIds = new Set(supervisorStep.details.subagents.map((s: any) => s.stream_id).filter(Boolean));
        streamCount = sIds.size;
      }

      let subCount = 0;
      if (streamCount > 0) {
        subCount = streamCount;
      } else if (supervisorStep?.details?.subagents?.length) {
        subCount = supervisorStep.details.subagents.length;
      } else {
        subCount = turnSteps.filter((s) => s.nodeName.startsWith("subagent:")).length;
      }

      const turnContentWidth =
        subCount > 1 ? (subCount - 1) * SUB_SPACING + NODE_WIDTH : NODE_WIDTH;
      const halfSpan = subCount > 1 ? ((subCount - 1) * SUB_SPACING) / 2 : 0;

      if (displayRuns.length === 1) {
        currentLeft = Math.max(100, Math.round((1200 - turnContentWidth) / 2));
      }

      const turnMinX = currentLeft;
      const turnCenterX = currentLeft + halfSpan;
      const turnMaxX = currentLeft + turnContentWidth;

      const layout = {
        subCount,
        turnWidth: turnContentWidth,
        halfSpan,
        turnMinX,
        turnCenterX,
        turnMaxX,
        gutterXFromPrev: idx > 0 ? Math.round(currentLeft - TURN_GUTTER / 2) : 0,
      };

      currentLeft = turnMaxX + TURN_GUTTER;
      return layout;
    });

    let previousTurnLastNodeId: string | null = null;
    let maxOverallY = 600;

    displayRuns.forEach((r, turnIdx) => {
      const isCurrentRunActive = r.status === "RUNNING" || r.status === "PENDING";
      const isSuccess = r.status === "SUCCESS";
      const isFailed = r.status === "FAILED";
      const isCancelled = r.status === "CANCELLED";
      const isRolledBack = r.status === "ROLLED_BACK";
      const isWaitingApproval = r.status === "WAITING_APPROVAL";

      // Steps belonging strictly to this specific run turn
      const turnSteps = steps.filter((s) => s.runId === r._id);

      const stepMap = new Map<string, any>();
      turnSteps.forEach((s) => stepMap.set(s.nodeName, s));

      const guardrailStep = stepMap.get("guardrail");
      const isBlocked = guardrailStep?.status === "blocked";
      const indexerStep = stepMap.get("codebase_indexer");
      const supervisorStep = stepMap.get("supervisor") || stepMap.get("planner");
      const researchStep = stepMap.get("researcher");
      const coderStep = stepMap.get("coder");
      const reviewerStep = stepMap.get("reviewer");
      const approvalStep = stepMap.get("approval") || stepMap.get("approval_gate");
      const testerStep = stepMap.get("tester");
      const reportStep = stepMap.get("report");
      const feedbackSteps = turnSteps.filter((s) => s.nodeName === "human_feedback");

      // Dynamic column center position for this turn
      const turnLayout = turnLayouts[turnIdx];
      const turnCenterX = turnLayout.turnCenterX;

      const turnStartY = 20;
      let currentY = 88;
      let lastNodeInTurn: string | null = null;

      // -------------------------------------------------------------
      // NODE 1: User Objective / Prompt Node (Root of the Turn)
      // -------------------------------------------------------------
      const promptNodeId = `run_${r._id}_prompt`;
      const turnNumber = r.sessionTurn || turnIdx + 1;
      const promptNode: CanvasNodeData = {
        id: promptNodeId,
        type: "prompt",
        title: "Task Requirements",
        subtitle: r.taskDescription || "Autonomous Task Execution",
        status: isCurrentRunActive ? "running" : "completed",
        iconName: "MessageSquareCode",
        colorScheme: "violet",
        runId: r._id,
        turnNumber,
        details: {
          taskDescription: r.taskDescription,
          repoUrl: r.repoUrl,
          createdAt: r.createdAt,
          modelName: r.modelName,
        },
        position: { x: turnCenterX, y: currentY },
      };

      nodeList.push(promptNode);
      rects[promptNode.id] = { x: turnCenterX, y: currentY, width: NODE_WIDTH, height: NODE_HEIGHT };
      lastNodeInTurn = promptNode.id;
      currentY += 140;

      // Connect from previous turn outcome/tester to this turn's prompt node
      if (previousTurnLastNodeId) {
        connList.push({
          fromId: previousTurnLastNodeId,
          toId: promptNode.id,
          isActive: isCurrentRunActive,
          isCompleted: !isCurrentRunActive,
          isCrossTurn: true,
          label: `Turn ${turnNumber} (Memory)`,
          gutterX: turnLayout.gutterXFromPrev,
        });
      }

      let activeParentNodeIds: string[] = [promptNode.id];

      // -------------------------------------------------------------
      // NODE 1b: Input Guardrail (screens the request before any agent runs)
      // -------------------------------------------------------------
      if (guardrailStep) {
        const warnings = (guardrailStep.details?.checks || []).filter((c: any) => c.severity === "warning").length;
        const guardNode: CanvasNodeData = {
          id: `run_${r._id}_guardrail`,
          type: "guardrail",
          title: "Input Guardrail",
          subtitle: isBlocked
            ? `Blocked: ${guardrailStep.details?.reason || "request not allowed"}`
            : warnings
            ? `Passed with ${warnings} warning${warnings === 1 ? "" : "s"}`
            : "Request passed all checks",
          status: isBlocked ? "failed" : "completed",
          iconName: isBlocked ? "ShieldX" : "ShieldCheck",
          colorScheme: isBlocked ? "rose" : "emerald",
          runId: r._id,
          turnNumber,
          rawStep: guardrailStep,
          details: guardrailStep.details,
          position: { x: turnCenterX, y: currentY },
        };
        nodeList.push(guardNode);
        rects[guardNode.id] = { x: turnCenterX, y: currentY, width: NODE_WIDTH, height: NODE_HEIGHT };
        activeParentNodeIds.forEach((pId) => {
          connList.push({ fromId: pId, toId: guardNode.id, isActive: false, isCompleted: !isBlocked });
        });
        activeParentNodeIds = [guardNode.id];
        lastNodeInTurn = guardNode.id;
        currentY += 140;

        if (isBlocked) {
          const blockedNode: CanvasNodeData = {
            id: `run_${r._id}_outcome`,
            type: "outcome",
            title: `Turn ${turnNumber} Blocked`,
            subtitle: "No agent ran: rephrase the request",
            status: "failed",
            iconName: "Ban",
            colorScheme: "rose",
            runId: r._id,
            turnNumber,
            details: {
              status: r.status,
              errorMessage: r.errorMessage,
              report: reportStep?.details?.markdown,
              usage: reportStep?.details?.usage,
            },
            position: { x: turnCenterX, y: currentY },
          };
          nodeList.push(blockedNode);
          rects[blockedNode.id] = { x: turnCenterX, y: currentY, width: NODE_WIDTH, height: NODE_HEIGHT };
          connList.push({ fromId: guardNode.id, toId: blockedNode.id, isActive: false, isCompleted: false });
          lastNodeInTurn = blockedNode.id;
          currentY += 140;
        }
      }

      // -------------------------------------------------------------
      // NODE 2: Codebase Intelligence (ONLY spawns if indexer executed)
      // -------------------------------------------------------------
      const shouldShowIndexer = Boolean(indexerStep);

      if (shouldShowIndexer) {
        const isDone = Boolean(indexerStep);
        const indexerNode: CanvasNodeData = {
          id: `run_${r._id}_indexer`,
          type: "indexer",
          title: "Codebase Intelligence",
          subtitle: "AST & Symbol Exploration",
          status: isDone ? "completed" : "running",
          iconName: "FolderTree",
          colorScheme: "cyan",
          runId: r._id,
          turnNumber,
          rawStep: indexerStep,
          details: indexerStep?.details,
          metrics: {
            files: indexerStep?.details?.total_files,
            symbols: indexerStep?.details?.total_symbols,
          },
          position: { x: turnCenterX, y: currentY },
        };

        nodeList.push(indexerNode);
        rects[indexerNode.id] = { x: turnCenterX, y: currentY, width: NODE_WIDTH, height: NODE_HEIGHT };

        activeParentNodeIds.forEach((pId) => {
          connList.push({
            fromId: pId,
            toId: indexerNode.id,
            isActive: !isDone && isCurrentRunActive,
            isCompleted: isDone,
          });
        });

        activeParentNodeIds = [indexerNode.id];
        lastNodeInTurn = indexerNode.id;
        currentY += 140;
      }

      // -------------------------------------------------------------
      // NODE 3: Lead Supervisor Node (Spawns on supervisor start/complete)
      // -------------------------------------------------------------
      const shouldShowSupervisor =
        Boolean(supervisorStep) ||
        (isCurrentRunActive && Boolean(indexerStep) && !coderStep);

      if (shouldShowSupervisor) {
        const isDone = Boolean(supervisorStep);

        // Check for dynamic subagents planned by supervisor
        let subagentsList: any[] = [];
        if (supervisorStep?.details?.subagents?.length) {
          subagentsList = supervisorStep.details.subagents;
        } else {
          turnSteps.forEach((s) => {
            if (s.nodeName.startsWith("subagent:")) {
              const subId = s.nodeName.replace("subagent:", "");
              subagentsList.push({
                id: subId,
                name: s.details?.name || subId,
                role: s.details?.role || "specialist",
                goal: s.details?.goal || "",
                depends_on: s.details?.depends_on || [],
              });
            }
          });
        }

        const supervisorNode: CanvasNodeData = {
          id: `run_${r._id}_supervisor`,
          type: "supervisor",
          title: "Lead Supervisor",
          subtitle: "Task Decomposition & Plan",
          status: isDone ? "completed" : "running",
          iconName: "Brain",
          colorScheme: "purple",
          runId: r._id,
          turnNumber,
          rawStep: supervisorStep,
          details: supervisorStep?.details,
          metrics: {
            subagentsCount: subagentsList.length > 0 ? subagentsList.length : undefined,
          },
          position: { x: turnCenterX, y: currentY },
        };

        nodeList.push(supervisorNode);
        rects[supervisorNode.id] = { x: turnCenterX, y: currentY, width: NODE_WIDTH, height: NODE_HEIGHT };

        activeParentNodeIds.forEach((pId) => {
          connList.push({
            fromId: pId,
            toId: supervisorNode.id,
            isActive: !isDone && isCurrentRunActive,
            isCompleted: isDone,
          });
        });

        activeParentNodeIds = [supervisorNode.id];
        lastNodeInTurn = supervisorNode.id;
        currentY += 140;

        // Sub-agents fan out from the research node when research ran, else the supervisor.
        let fanOutFromId = supervisorNode.id;

        // -----------------------------------------------------------
        // NODE 3b: MCP Research Agent (ONLY spawns if research ran)
        // -----------------------------------------------------------
        if (researchStep) {
          const toolCalls = researchStep.details?.tool_calls?.length ?? 0;
          const researchFailed = researchStep.status === "failed";
          const researchNode: CanvasNodeData = {
            id: `run_${r._id}_research`,
            type: "research",
            title: "Research Agent",
            subtitle: researchFailed ? "MCP research failed, continued without it" : "External docs via MCP tools",
            status: researchFailed ? "failed" : "completed",
            iconName: "Globe",
            colorScheme: "cyan",
            runId: r._id,
            turnNumber,
            rawStep: researchStep,
            details: researchStep.details,
            metrics: { toolCalls },
            position: { x: turnCenterX, y: currentY },
          };
          nodeList.push(researchNode);
          rects[researchNode.id] = { x: turnCenterX, y: currentY, width: NODE_WIDTH, height: NODE_HEIGHT };
          connList.push({ fromId: supervisorNode.id, toId: researchNode.id, isActive: false, isCompleted: true });
          fanOutFromId = researchNode.id;
          activeParentNodeIds = [researchNode.id];
          lastNodeInTurn = researchNode.id;
          currentY += 140;
        }

        // -----------------------------------------------------------
        // SUB-AGENTS & HIERARCHICAL MULTI-DEPTH TASK STREAMS
        // -----------------------------------------------------------
        const subagentNodeIds: string[] = [];

        // Detect if we have hierarchical streams
        const rawRunStreams = (r as any).taskStreams || supervisorStep?.details?.task_streams;
        let taskStreams: Array<{ stream_id: string; stream_title: string; nodes: any[] }> = [];

        if (Array.isArray(rawRunStreams) && rawRunStreams.length > 0) {
          taskStreams = rawRunStreams;
        } else if (subagentsList.some((s) => s.stream_id)) {
          const streamMap = new Map<string, { stream_id: string; stream_title: string; nodes: any[] }>();
          subagentsList.forEach((sa) => {
            const sId = sa.stream_id || "stream_core";
            const sTitle = sa.stream_title || sId.replace("stream_", "").replace(/_/g, " ").replace(/\b\w/g, (c: string) => c.toUpperCase());
            if (!streamMap.has(sId)) {
              streamMap.set(sId, { stream_id: sId, stream_title: sTitle, nodes: [] });
            }
            streamMap.get(sId)!.nodes.push(sa);
          });
          taskStreams = Array.from(streamMap.values());
        }

        const STREAM_COLORS: Array<CanvasNodeData["colorScheme"]> = ["indigo", "amber", "blue", "purple", "cyan"];

        if (taskStreams.length > 0) {
          const numStreams = taskStreams.length;
          const streamSpacing = SUB_SPACING;
          const totalStreamsWidth = (numStreams - 1) * streamSpacing;
          const streamsStartX = turnCenterX - totalStreamsWidth / 2;
          const DEPTH_ROW_HEIGHT = 140;

          let maxStreamDepth = 1;
          const terminalNodeIds: string[] = [];

          taskStreams.forEach((st, streamIdx) => {
            const streamX = streamsStartX + streamIdx * streamSpacing;
            const streamColor = STREAM_COLORS[streamIdx % STREAM_COLORS.length];
            const sortedNodes = [...st.nodes].sort((a, b) => (a.depth || 1) - (b.depth || 1));

            sortedNodes.forEach((sa, nodeIdx) => {
              const nodeDepth = sa.depth || (nodeIdx + 1);
              if (nodeDepth > maxStreamDepth) maxStreamDepth = nodeDepth;
              const nodeY = currentY + (nodeDepth - 1) * DEPTH_ROW_HEIGHT;

              const subStep =
                stepMap.get(`subagent:${sa.id}`) ||
                stepMap.get(`subagent:${sa.role}`) ||
                stepMap.get(sa.id) ||
                stepMap.get(sa.role);

              let saStatus: CanvasNodeData["status"] = "idle";
              if (subStep?.status === "completed" || Boolean(coderStep)) {
                saStatus = "completed";
              } else if (subStep?.status === "running") {
                saStatus = "running";
              } else if (isDone && isCurrentRunActive && !coderStep && (streamIdx === 0 && nodeIdx === 0 || !subagentsList.some(s => stepMap.get(`subagent:${s.id}`)?.status === "running"))) {
                saStatus = "running";
              }

              const saNode: CanvasNodeData = {
                id: `run_${r._id}_subagent_${sa.id}`,
                type: "subagent",
                title: sa.name || `Sub-Agent: ${sa.id}`,
                subtitle: sa.role ? `${sa.role.replace(/_/g, " ")} (D${nodeDepth})` : `Specialist (D${nodeDepth})`,
                status: saStatus,
                iconName: "Bot",
                colorScheme: streamColor,
                runId: r._id,
                turnNumber,
                subagentId: sa.id,
                subagentRole: sa.role,
                details: { ...sa, ...(subStep?.details || {}) },
                position: { x: streamX, y: nodeY },
              };

              nodeList.push(saNode);
              rects[saNode.id] = { x: streamX, y: nodeY, width: NODE_WIDTH, height: NODE_HEIGHT };
              subagentNodeIds.push(saNode.id);

              // Connect from parent:
              // Root of stream connects to Lead Supervisor (or the research node after it)
              if (nodeIdx === 0) {
                connList.push({
                  fromId: fanOutFromId,
                  toId: saNode.id,
                  isActive: saStatus === "running",
                  isCompleted: saStatus === "completed",
                });
              } else {
                // Connect from preceding node in the same stream
                const prevNode = sortedNodes[nodeIdx - 1];
                const prevNodeId = `run_${r._id}_subagent_${prevNode.id}`;
                connList.push({
                  fromId: prevNodeId,
                  toId: saNode.id,
                  isActive: saStatus === "running",
                  isCompleted: saStatus === "completed",
                });
              }

              // If leaf node of stream, mark as terminal for Fleet Convergence
              if (nodeIdx === sortedNodes.length - 1) {
                terminalNodeIds.push(saNode.id);
              }
            });
          });

          // Fleet Convergence Join Node
          const convergenceY = currentY + maxStreamDepth * DEPTH_ROW_HEIGHT;
          const convStep = turnSteps.find((s) => s.nodeName === "fleet_convergence") || coderStep;
          const isConvDone = Boolean(convStep) || Boolean(reviewerStep) || isSuccess;
          const isConvRunning = !isConvDone && isCurrentRunActive && subagentNodeIds.length > 0;

          const convergenceNode: CanvasNodeData = {
            id: `run_${r._id}_convergence`,
            type: "convergence",
            title: "Fleet Convergence Join",
            subtitle: `${taskStreams.length} Parallel Streams Unified`,
            status: isConvDone ? "completed" : isConvRunning ? "running" : "idle",
            iconName: "GitMerge",
            colorScheme: "indigo",
            runId: r._id,
            turnNumber,
            metrics: {
              totalStreams: taskStreams.length,
              subagentsCount: subagentsList.length,
            },
            details: convStep?.details || {
              total_streams: taskStreams.length,
              total_subagents: subagentsList.length,
            },
            position: { x: turnCenterX, y: convergenceY },
          };

          nodeList.push(convergenceNode);
          rects[convergenceNode.id] = { x: turnCenterX, y: convergenceY, width: NODE_WIDTH, height: NODE_HEIGHT };

          // Fan-in: Connect all terminal stream nodes to Fleet Convergence Join Node
          terminalNodeIds.forEach((tId) => {
            connList.push({
              fromId: tId,
              toId: convergenceNode.id,
              isActive: isConvRunning,
              isCompleted: isConvDone,
            });
          });

          activeParentNodeIds = [convergenceNode.id];
          lastNodeInTurn = convergenceNode.id;
          currentY = convergenceY + 140;

        } else if (subagentsList.length > 0) {
          const count = subagentsList.length;
          const subSpacing = SUB_SPACING;
          const totalSubWidth = (count - 1) * subSpacing;
          const subStartX = turnCenterX - totalSubWidth / 2;

          subagentsList.forEach((sa, i) => {
            const subStep =
              stepMap.get(`subagent:${sa.id}`) ||
              stepMap.get(`subagent:${sa.role}`) ||
              stepMap.get(sa.id) ||
              stepMap.get(sa.role);

            let saStatus: CanvasNodeData["status"] = "idle";
            if (subStep?.status === "completed" || Boolean(coderStep)) {
              saStatus = "completed";
            } else if (subStep?.status === "running") {
              saStatus = "running";
            } else if (isDone && isCurrentRunActive && !coderStep && (i === 0 || !subagentsList.some(s => stepMap.get(`subagent:${s.role}`)?.status === "running"))) {
              saStatus = "running";
            }

            const posX = subStartX + i * subSpacing;
            const saNode: CanvasNodeData = {
              id: `run_${r._id}_subagent_${sa.id}`,
              type: "subagent",
              title: sa.name || `Sub-Agent: ${sa.id}`,
              subtitle: sa.role ? `${sa.role.replace("_", " ")} role` : "Specialist",
              status: saStatus,
              iconName: "Bot",
              colorScheme: i % 2 === 0 ? "indigo" : "amber",
              runId: r._id,
              turnNumber,
              subagentId: sa.id,
              subagentRole: sa.role,
              details: { ...sa, ...(subStep?.details || {}) },
              position: { x: posX, y: currentY },
            };

            nodeList.push(saNode);
            rects[saNode.id] = { x: posX, y: currentY, width: NODE_WIDTH, height: NODE_HEIGHT };
            subagentNodeIds.push(saNode.id);

            // Connect supervisor (or research node) to EVERY branched subagent (fan-out)
            connList.push({
              fromId: fanOutFromId,
              toId: saNode.id,
              isActive: saStatus === "running",
              isCompleted: saStatus === "completed",
            });
          });

          // All subagents converge into the next active pipeline step (fan-in)
          activeParentNodeIds = subagentNodeIds;
          lastNodeInTurn = subagentNodeIds[subagentNodeIds.length - 1];
          currentY += 140;
        }

        // -----------------------------------------------------------
        // NODE 4: Single Coder Agent (ONLY if no subagents branched)
        // -----------------------------------------------------------
        const shouldShowCoder =
          subagentNodeIds.length === 0 &&
          (Boolean(coderStep) ||
            (isCurrentRunActive && Boolean(supervisorStep) && !reviewerStep));

        if (shouldShowCoder) {
          const isDone = Boolean(coderStep);
          const coderNode: CanvasNodeData = {
            id: `run_${r._id}_coder`,
            type: "coder",
            title: "Coder Agent",
            subtitle: "Targeted Unified Diff Patch",
            status: isDone ? "completed" : "running",
            iconName: "Code2",
            colorScheme: "blue",
            runId: r._id,
            turnNumber,
            rawStep: coderStep,
            details: coderStep?.details,
            metrics: {
              patchApplied: coderStep?.details?.patch_applied,
              attempt: coderStep?.details?.attempt,
            },
            position: { x: turnCenterX, y: currentY },
          };

          nodeList.push(coderNode);
          rects[coderNode.id] = { x: turnCenterX, y: currentY, width: NODE_WIDTH, height: NODE_HEIGHT };

          activeParentNodeIds.forEach((pId) => {
            connList.push({
              fromId: pId,
              toId: coderNode.id,
              isActive: !isDone && isCurrentRunActive,
              isCompleted: isDone,
            });
          });

          activeParentNodeIds = [coderNode.id];
          lastNodeInTurn = coderNode.id;
          currentY += 140;
        }

        // -----------------------------------------------------------
        // NODE 5: Security Reviewer (ONLY spawns if reviewerStep ran)
        // -----------------------------------------------------------
        const shouldShowReviewer = Boolean(reviewerStep);

        if (shouldShowReviewer) {
          const isDone = Boolean(reviewerStep);
          const reviewerNode: CanvasNodeData = {
            id: `run_${r._id}_reviewer`,
            type: "reviewer",
            title: "Security & AST Review",
            subtitle: "Secrets & Vulnerability Scan",
            status: isDone ? "completed" : "running",
            iconName: "ShieldCheck",
            colorScheme: "emerald",
            runId: r._id,
            turnNumber,
            rawStep: reviewerStep,
            details: reviewerStep?.details,
            metrics: {
              score: reviewerStep?.details?.score || 100,
            },
            position: { x: turnCenterX, y: currentY },
          };

          nodeList.push(reviewerNode);
          rects[reviewerNode.id] = { x: turnCenterX, y: currentY, width: NODE_WIDTH, height: NODE_HEIGHT };

          activeParentNodeIds.forEach((pId) => {
            connList.push({
              fromId: pId,
              toId: reviewerNode.id,
              isActive: !isDone && isCurrentRunActive,
              isCompleted: isDone,
            });
          });

          activeParentNodeIds = [reviewerNode.id];
          lastNodeInTurn = reviewerNode.id;
          currentY += 140;
        }

        // -----------------------------------------------------------
        // NODE 6: Human Approval Gate (ONLY spawns if triggered)
        // -----------------------------------------------------------
        const shouldShowApproval =
          Boolean(approvalStep) || isWaitingApproval;

        if (shouldShowApproval) {
          const isDone = Boolean(approvalStep) && !isWaitingApproval;
          const revision = approvalStep?.details?.revision || feedbackSteps.length || 0;
          const isReview = approvalStep?.details?.risk_level === "REVIEW";
          const approvalNode: CanvasNodeData = {
            id: `run_${r._id}_approval`,
            type: "approval",
            title: isReview ? "Human Review" : "HITL Risk Gate",
            subtitle: isWaitingApproval
              ? revision
                ? `Revision ${revision} ready for review`
                : "User Action Required"
              : feedbackSteps.length
              ? `${feedbackSteps.length} change request${feedbackSteps.length === 1 ? "" : "s"} handled`
              : "Risk Evaluator Pass",
            status: isWaitingApproval ? "waiting_approval" : "completed",
            iconName: isWaitingApproval ? "ShieldAlert" : "ShieldCheck",
            colorScheme: isWaitingApproval ? "amber" : "slate",
            runId: r._id,
            turnNumber,
            rawStep: approvalStep,
            details: {
              ...(approvalStep?.details || {}),
              feedback_rounds: feedbackSteps.map((s) => s.details),
            },
            metrics: {
              riskReason: isWaitingApproval
                ? isReview
                  ? "Approve, or request changes"
                  : "Approval required before file changes"
                : undefined,
              revision: revision || undefined,
            },
            position: { x: turnCenterX, y: currentY },
          };

          nodeList.push(approvalNode);
          rects[approvalNode.id] = { x: turnCenterX, y: currentY, width: NODE_WIDTH, height: NODE_HEIGHT };

          activeParentNodeIds.forEach((pId) => {
            connList.push({
              fromId: pId,
              toId: approvalNode.id,
              isActive: isWaitingApproval,
              isCompleted: isDone,
            });
          });

          activeParentNodeIds = [approvalNode.id];
          lastNodeInTurn = approvalNode.id;
          currentY += 140;
        }

        // -----------------------------------------------------------
        // NODE 7: Sandbox Tester (ONLY spawns if testerStep ran)
        // -----------------------------------------------------------
        const shouldShowTester = Boolean(testerStep);

        if (shouldShowTester) {
          const isDone = Boolean(testerStep);
          const testerNode: CanvasNodeData = {
            id: `run_${r._id}_tester`,
            type: "tester",
            title: r.targetType === "esp32" ? "PlatformIO Flash & HIL" : "Docker Sandbox",
            subtitle: r.targetType === "esp32" ? "Flash & Serial Verify" : "Pytest Test Suite",
            status: isDone ? (isSuccess ? "completed" : "failed") : "running",
            iconName: "Terminal",
            colorScheme: "slate",
            runId: r._id,
            turnNumber,
            rawStep: testerStep,
            details: testerStep?.details,
            metrics: {
              testsPassed: testerStep?.details?.test_passed,
            },
            position: { x: turnCenterX, y: currentY },
          };

          nodeList.push(testerNode);
          rects[testerNode.id] = { x: turnCenterX, y: currentY, width: NODE_WIDTH, height: NODE_HEIGHT };

          activeParentNodeIds.forEach((pId) => {
            connList.push({
              fromId: pId,
              toId: testerNode.id,
              isActive: !isDone && isCurrentRunActive,
              isCompleted: isDone,
            });
          });

          activeParentNodeIds = [testerNode.id];
          lastNodeInTurn = testerNode.id;
          currentY += 140;
        }

        // -----------------------------------------------------------
        // NODE 8: Outcome Node (Spawns on final verification or stop)
        // -----------------------------------------------------------
        if (isSuccess || isFailed || isRolledBack || isCancelled) {
          const outcomeNode: CanvasNodeData = {
            id: `run_${r._id}_outcome`,
            type: "outcome",
            title: isSuccess
              ? `Turn ${turnNumber} Verified (Passed)`
              : isCancelled
              ? `Turn ${turnNumber} Halted`
              : "Turn Finished",
            subtitle: isSuccess
              ? "All execution tasks verified"
              : isCancelled
              ? "Execution stopped by user"
              : isRolledBack
              ? "Auto-rolled back to clean git state"
              : r.errorMessage || "Review logs",
            status: isSuccess ? "completed" : "failed",
            iconName: isSuccess ? "CheckCircle2" : isCancelled ? "Square" : isRolledBack ? "RotateCcw" : "XCircle",
            colorScheme: isSuccess ? "emerald" : isCancelled ? "amber" : "rose",
            runId: r._id,
            turnNumber,
            details: {
              status: r.status,
              appliedPatch: r.appliedPatch,
              testOutput: r.testOutput,
              errorMessage: r.errorMessage,
              report: reportStep?.details?.markdown,
              usage: reportStep?.details?.usage,
            },
            position: { x: turnCenterX, y: currentY },
          };

          nodeList.push(outcomeNode);
          rects[outcomeNode.id] = { x: turnCenterX, y: currentY, width: NODE_WIDTH, height: NODE_HEIGHT };

          activeParentNodeIds.forEach((pId) => {
            connList.push({
              fromId: pId,
              toId: outcomeNode.id,
              isActive: false,
              isCompleted: isSuccess,
            });
          });

          lastNodeInTurn = outcomeNode.id;
          currentY += 140;
        }
      }

      // Track max height
      if (currentY > maxOverallY) maxOverallY = currentY;

      // ONLY record bounding frame once the turn/task has COMPLETED (not in live runtime)
      const isTurnCompleted = isSuccess || isFailed || isRolledBack || isCancelled;
      if (isTurnCompleted) {
        const palette = N8N_PALETTES[turnIdx % N8N_PALETTES.length];
        const turnFrameHeight = Math.max(340, currentY + 24 - turnStartY);
        frames.push({
          id: `turn_frame_${r._id}`,
          runId: r._id,
          turnNumber,
          taskTitle: getShortTaskContext(r.taskDescription),
          status: isSuccess
            ? "completed"
            : isCancelled
            ? "failed"
            : isFailed
            ? "failed"
            : isWaitingApproval
            ? "waiting_approval"
            : isRolledBack
            ? "rolled_back"
            : "completed",
          x: turnLayout.turnMinX - 24,
          y: turnStartY,
          width: turnLayout.turnWidth + 48,
          height: turnFrameHeight,
          palette,
          commitSha: r.commitSha,
        });
      }

      // Retain last node of this turn for cross-turn connection to next turn
      previousTurnLastNodeId = lastNodeInTurn;
    });

    const maxNodeX = nodeList.reduce(
      (max, n) => Math.max(max, (n.position?.x || 0) + NODE_WIDTH + 150),
      1200
    );
    const calculatedWidth = Math.max(maxNodeX, currentLeft + 150);
    const calculatedHeight = Math.max(1200, maxOverallY + 200);

    return {
      nodes: nodeList,
      connections: connList,
      nodeRects: rects,
      turnFrames: frames,
      canvasWidth: calculatedWidth,
      canvasHeight: calculatedHeight,
    };
  }, [displayRuns, steps, run]);

  // When a run's graph first renders in a viewport narrower than the canvas
  // (phones, tablets, an open sidebar), scroll so the first node is centred
  // instead of showing the empty left edge.
  const centeredRunRef = useRef<string | null>(null);
  useEffect(() => {
    const container = containerRef.current;
    const runId = run?._id ?? null;
    if (!container || nodes.length === 0 || centeredRunRef.current === runId) return;
    const firstNode = container.querySelector<HTMLElement>(".animate-node-pop");
    if (!firstNode || container.scrollWidth <= container.clientWidth) return;
    const nodeRect = firstNode.getBoundingClientRect();
    const boxRect = container.getBoundingClientRect();
    const nodeCenter = nodeRect.left - boxRect.left + container.scrollLeft + nodeRect.width / 2;
    container.scrollLeft = Math.max(0, nodeCenter - container.clientWidth / 2);
    centeredRunRef.current = runId;
  }, [nodes.length, run?._id]);

  // Zoom handlers
  const handleZoomIn = () => setZoom((z) => Math.min(1.5, z + 0.1));
  const handleZoomOut = () => setZoom((z) => Math.max(0.5, z - 0.1));
  const handleReset = () => {
    setZoom(1);
    setPan({ x: 0, y: 0 });
  };

  // Node selection handler with payload
  const handleNodeClick = (nodeId: string) => {
    const found = nodes.find((n) => n.id === nodeId);
    onSelectNode(nodeId, found);
  };

  // Revert Confirmation Handler: animates sequential pruning & calls backend + Convex
  const handleConfirmRevert = async () => {
    if (!revertModalTarget) return;
    setIsReverting(true);

    const targetTurn = revertModalTarget.turnNumber;
    const allTurnNumbers = displayRuns
      .map((r: any) => r.sessionTurn || 1)
      .sort((a: number, b: number) => a - b);
    const turnsToPrune = allTurnNumbers.filter((t: number) => t > targetTurn).reverse();

    // 1. Animate sequential one-by-one pruning (from newest turn down to target)
    for (const turnNum of turnsToPrune) {
      setPruningTurnNumbers((prev) => [...prev, turnNum]);
      await new Promise((resolve) => setTimeout(resolve, 300));
    }

    // 2. Call backend API to physically rollback git & clean local files
    try {
      const backendUrl = process.env.NEXT_PUBLIC_BACKEND_URL || "http://127.0.0.1:8000";
      const targetRun = displayRuns.find((r: any) => (r.sessionTurn || 1) === targetTurn);
      const sessId = sessionId || targetRun?.sessionId || run?.sessionId;
      const repo = activeRepo || targetRun?.repoUrl || run?.repoUrl;

      await fetch(`${backendUrl}/api/tasks/revert`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          session_id: sessId,
          repo_path: repo,
          target_turn: targetTurn,
          target_commit_sha: revertModalTarget.commitSha || targetRun?.commitSha,
        }),
      });

      // 3. Prune Convex database records (triggers reactive sync)
      if (sessId) {
        await revertSessionMutation({
          sessionId: sessId,
          targetTurn: targetTurn,
        });
      }
    } catch (err) {
      console.error("Revert execution error:", err);
    } finally {
      setIsReverting(false);
      setRevertModalTarget(null);
      setPruningTurnNumbers([]);
    }
  };

  const activeMenuFrame = turnFrames.find((f) => f.id === openMenuTurnId);

  return (
    <div
      onClick={() => setOpenMenuTurnId(null)}
      className="relative w-full h-full n8n-canvas-bg overflow-hidden flex flex-col select-none"
    >
      {/* Zoom / Canvas Controls (Floating Bottom-Left) */}
      <div className="absolute bottom-6 left-6 z-20 flex items-center gap-1 p-1 bg-white border border-slate-200/90 rounded-xl shadow-sm">
        <button
          onClick={handleZoomOut}
          className="p-1.5 rounded-lg hover:bg-slate-100 text-slate-600 transition-colors cursor-pointer"
          title="Zoom Out"
        >
          <ZoomOut className="w-4 h-4" />
        </button>
        <span className="px-2 text-xs font-mono font-medium text-slate-600">
          {Math.round(zoom * 100)}%
        </span>
        <button
          onClick={handleZoomIn}
          className="p-1.5 rounded-lg hover:bg-slate-100 text-slate-600 transition-colors cursor-pointer"
          title="Zoom In"
        >
          <ZoomIn className="w-4 h-4" />
        </button>
        <div className="w-px h-4 bg-slate-200 mx-0.5" />
        <button
          onClick={handleReset}
          className="p-1.5 rounded-lg hover:bg-slate-100 text-slate-600 transition-colors cursor-pointer"
          title="Reset View"
        >
          <Maximize2 className="w-4 h-4" />
        </button>
      </div>

      {/* Main Graph Area */}
      <div
        ref={containerRef}
        className="flex-1 w-full h-full overflow-auto relative p-12 transition-transform origin-top-left"
        style={{
          transform: `scale(${zoom}) translate(${pan.x}px, ${pan.y}px)`,
        }}
      >
        <div
          className="relative mx-auto pb-40"
          style={{
            minWidth: `${canvasWidth}px`,
            minHeight: `${canvasHeight}px`,
          }}
        >
          {/* Subtle Turn Section Frames (Rendered ONLY after turn completes, with n8n colors) */}
          {turnFrames.map((frame) => {
            const isPruning = pruningTurnNumbers.includes(frame.turnNumber);
            const isFrameMenuOpen = openMenuTurnId === frame.id;
            const isFrameRevertTarget = revertModalTarget && frame.turnNumber >= revertModalTarget.turnNumber;
            const isFrameTranslucent = isFrameMenuOpen || isFrameRevertTarget;

            return (
              <div
                key={frame.id}
                className={`absolute rounded-2xl border border-dashed ${frame.palette.border} ${frame.palette.bg} transition-all duration-200 ${
                  isPruning
                    ? "opacity-0 scale-95 pointer-events-none"
                    : isFrameTranslucent
                    ? "opacity-40"
                    : "opacity-100 scale-100"
                }`}
                style={{
                  left: `${frame.x}px`,
                  top: `${frame.y}px`,
                  width: `${frame.width}px`,
                  height: `${frame.height}px`,
                  zIndex: 0,
                }}
              >
                {/* Subtle Section Header Tag (Clean n8n style) */}
                <div
                  className={`absolute top-3 left-4 flex items-center gap-1.5 px-2.5 py-1 ${frame.palette.headerBg} border ${frame.palette.headerBorder} rounded-lg text-[11px] ${frame.palette.headerText} shadow-[0_1px_2px_rgba(0,0,0,0.03)] select-none whitespace-nowrap pointer-events-none`}
                >
                  <span className="font-bold whitespace-nowrap">Turn {frame.turnNumber}</span>
                  <span className="opacity-40">•</span>
                  <span className="font-semibold truncate max-w-[200px]">
                    {frame.taskTitle}
                  </span>
                  <span className={`w-1.5 h-1.5 rounded-full ${frame.palette.dot} ml-0.5 flex-shrink-0`} />
                </div>

                {/* Vertical Three-Dot Action Button on Top-Right */}
                <div className="absolute top-3 right-4 pointer-events-auto">
                  <button
                    onClick={(e) => {
                      e.stopPropagation();
                      setOpenMenuTurnId(openMenuTurnId === frame.id ? null : frame.id);
                    }}
                    className={`p-1.5 rounded-lg ${frame.palette.headerBg} border ${frame.palette.headerBorder} hover:brightness-95 text-slate-700 transition-colors cursor-pointer shadow-xs`}
                    title={`Turn ${frame.turnNumber} options`}
                  >
                    <MoreVertical className="w-3.5 h-3.5" />
                  </button>
                </div>
              </div>
            );
          })}

          {/* SVG Connector Wires */}
          <ConnectorWires connections={connections} nodeRects={nodeRects} />

          {/* Render All Dynamically Spawned Workflow Nodes */}
          {nodes.map((node) => {
            const pos = node.position || { x: 0, y: 0 };
            const isPruning = node.turnNumber !== undefined && pruningTurnNumbers.includes(node.turnNumber);
            const isTaskMenuOpen = activeMenuFrame && node.turnNumber === activeMenuFrame.turnNumber;
            const isTaskRevertTarget = revertModalTarget && node.turnNumber !== undefined && node.turnNumber >= revertModalTarget.turnNumber;
            const isTranslucent = isTaskMenuOpen || isTaskRevertTarget;

            return (
              <div
                key={node.id}
                style={{
                  position: "absolute",
                  left: `${pos.x}px`,
                  top: `${pos.y}px`,
                  zIndex: isTranslucent ? 4 : 5,
                }}
                className={`transition-all duration-200 ${
                  isPruning
                    ? "opacity-0 scale-90 pointer-events-none"
                    : isTranslucent
                    ? "opacity-35 filter contrast-90 scale-[0.99]"
                    : "opacity-100 scale-100"
                }`}
              >
                <WorkflowNode
                  node={node}
                  isSelected={selectedNodeId === node.id}
                  onSelect={handleNodeClick}
                />
              </div>
            );
          })}

          {/* Dedicated Overlay Popover: Rendered strictly AFTER nodes in DOM for instant front-z-index & crisp visuals */}
          {activeMenuFrame && (
            <div
              onClick={(e) => e.stopPropagation()}
              style={{
                position: "absolute",
                top: `${activeMenuFrame.y + 46}px`,
                left: `${activeMenuFrame.x + activeMenuFrame.width - 208}px`,
                zIndex: 100,
              }}
              className="w-48 bg-white rounded-xl shadow-2xl border border-slate-200 py-1.5 ring-1 ring-black/10 select-none"
            >
              <button
                onClick={() => {
                  setOpenMenuTurnId(null);
                  setRevertModalTarget(activeMenuFrame);
                }}
                className="w-full px-3 py-2 text-left flex items-center gap-2 hover:bg-amber-50 text-slate-700 hover:text-amber-900 text-xs font-semibold transition-colors cursor-pointer"
              >
                <RotateCcw className="w-3.5 h-3.5 text-amber-600" />
                <span>Revert Changes</span>
              </button>
            </div>
          )}
        </div>
      </div>

      {/* Revert Confirmation Modal */}
      <RevertConfirmationModal
        isOpen={Boolean(revertModalTarget)}
        onClose={() => setRevertModalTarget(null)}
        onConfirm={handleConfirmRevert}
        isReverting={isReverting}
        targetTurn={revertModalTarget?.turnNumber || 1}
        taskTitle={revertModalTarget?.taskTitle || ""}
        totalTurns={displayRuns.length}
        repoPath={activeRepo || run?.repoUrl || "workspace"}
        commitSha={revertModalTarget?.commitSha}
      />
    </div>
  );
}
