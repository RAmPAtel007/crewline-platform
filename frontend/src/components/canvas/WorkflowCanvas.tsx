"use client";

import React, { useState, useMemo, useEffect, useRef } from "react";
import { CanvasNodeData, NodeConnection } from "./types";
import { WorkflowNode } from "./WorkflowNode";
import { ConnectorWires } from "./ConnectorWires";
import { ZoomIn, ZoomOut, Maximize2, Sparkles, FolderCode, GitBranch } from "lucide-react";

interface WorkflowCanvasProps {
  run?: any;
  runs?: any[];
  steps?: any[];
  selectedNodeId: string | null;
  onSelectNode: (nodeId: string, nodeData?: CanvasNodeData) => void;
}

export function WorkflowCanvas({
  run,
  runs = [],
  steps = [],
  selectedNodeId,
  onSelectNode,
}: WorkflowCanvasProps) {
  const [zoom, setZoom] = useState(1);
  const [pan, setPan] = useState({ x: 0, y: 0 });
  const containerRef = useRef<HTMLDivElement>(null);

  // Normalize all runs in current workspace session (chronological order)
  const displayRuns = useMemo(() => {
    if (runs && runs.length > 0) return runs;
    if (run) return [run];
    return [];
  }, [runs, run]);

  // Dynamically build graph nodes and wires step-by-step across all turns
  const { nodes, connections, nodeRects, canvasWidth, canvasHeight } = useMemo(() => {
    const nodeList: CanvasNodeData[] = [];
    const connList: NodeConnection[] = [];
    const rects: Record<string, { x: number; y: number; width: number; height: number }> = {};

    const NODE_WIDTH = 280;
    const NODE_HEIGHT = 110;
    const SUB_SPACING = 310;
    const TURN_GUTTER = 160;

    // Pre-calculate dynamic turn layouts based on subagent counts to prevent horizontal overlap
    let currentLeft = displayRuns.length === 1 ? 420 : 100;
    const turnLayouts = displayRuns.map((r, idx) => {
      let turnSteps = steps.filter((s) => s.runId === r._id);
      if (turnSteps.length === 0 && r._id === run?._id) {
        turnSteps = steps;
      }
      const supervisorStep = turnSteps.find(
        (s) => s.nodeName === "supervisor" || s.nodeName === "planner"
      );
      let subCount = 0;
      if (supervisorStep?.details?.subagents?.length) {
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
      const isCurrentRunActive = r.status === "RUNNING";
      const isSuccess = r.status === "SUCCESS";
      const isFailed = r.status === "FAILED";
      const isRolledBack = r.status === "ROLLED_BACK";
      const isWaitingApproval = r.status === "WAITING_APPROVAL";

      // Steps belonging to this specific run turn
      let turnSteps = steps.filter((s) => s.runId === r._id);
      if (turnSteps.length === 0 && r._id === run?._id) {
        turnSteps = steps;
      }

      const stepMap = new Map<string, any>();
      turnSteps.forEach((s) => stepMap.set(s.nodeName, s));

      const indexerStep = stepMap.get("codebase_indexer");
      const supervisorStep = stepMap.get("supervisor") || stepMap.get("planner");
      const coderStep = stepMap.get("coder");
      const reviewerStep = stepMap.get("reviewer");
      const approvalStep = stepMap.get("approval");
      const testerStep = stepMap.get("tester");

      // Dynamic column center position for this turn
      const turnLayout = turnLayouts[turnIdx];
      const turnCenterX = turnLayout.turnCenterX;

      let currentY = 50;
      let lastNodeInTurn: string | null = null;

      // -------------------------------------------------------------
      // NODE 1: User Objective / Prompt Node (Root of the Turn)
      // -------------------------------------------------------------
      const promptNodeId = `run_${r._id}_prompt`;
      const turnNumber = r.sessionTurn || turnIdx + 1;
      const promptNode: CanvasNodeData = {
        id: promptNodeId,
        type: "prompt",
        title: `Turn ${turnNumber}: Prompt Input`,
        subtitle: r.taskDescription || "Autonomous Task Prompt",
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

        // -----------------------------------------------------------
        // SUB-AGENTS (Dynamically branch below supervisor)
        // -----------------------------------------------------------
        const subagentNodeIds: string[] = [];
        if (subagentsList.length > 0) {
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

            // Connect supervisor to EVERY branched subagent (Lead Supervisor fan-out)
            connList.push({
              fromId: supervisorNode.id,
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
          const approvalNode: CanvasNodeData = {
            id: `run_${r._id}_approval`,
            type: "approval",
            title: "HITL Risk Gate",
            subtitle: isWaitingApproval ? "User Action Required" : "Risk Evaluator Pass",
            status: isWaitingApproval ? "waiting_approval" : "completed",
            iconName: isWaitingApproval ? "ShieldAlert" : "ShieldCheck",
            colorScheme: isWaitingApproval ? "amber" : "slate",
            runId: r._id,
            turnNumber,
            rawStep: approvalStep,
            details: approvalStep?.details,
            metrics: {
              riskReason: isWaitingApproval ? "Approval required before file changes" : undefined,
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
        // NODE 8: Outcome Node (Spawns on final verification)
        // -----------------------------------------------------------
        if (isSuccess || isFailed || isRolledBack) {
          const outcomeNode: CanvasNodeData = {
            id: `run_${r._id}_outcome`,
            type: "outcome",
            title: isSuccess ? `Turn ${turnNumber} Verified (Passed)` : "Turn Finished",
            subtitle: isSuccess
              ? "All execution tasks verified"
              : isRolledBack
              ? "Auto-rolled back to clean git state"
              : r.errorMessage || "Review logs",
            status: isSuccess ? "completed" : "failed",
            iconName: isSuccess ? "CheckCircle2" : isRolledBack ? "RotateCcw" : "XCircle",
            colorScheme: isSuccess ? "emerald" : "rose",
            runId: r._id,
            turnNumber,
            details: {
              status: r.status,
              appliedPatch: r.appliedPatch,
              testOutput: r.testOutput,
              errorMessage: r.errorMessage,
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
      canvasWidth: calculatedWidth,
      canvasHeight: calculatedHeight,
    };
  }, [displayRuns, steps, run]);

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

  return (
    <div className="relative w-full h-full n8n-canvas-bg overflow-hidden flex flex-col select-none">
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
          {/* SVG Connector Wires */}
          <ConnectorWires connections={connections} nodeRects={nodeRects} />

          {/* Render All Dynamically Spawned Workflow Nodes */}
          {nodes.map((node) => {
            const pos = node.position || { x: 0, y: 0 };
            return (
              <div
                key={node.id}
                style={{
                  position: "absolute",
                  left: `${pos.x}px`,
                  top: `${pos.y}px`,
                }}
              >
                <WorkflowNode
                  node={node}
                  isSelected={selectedNodeId === node.id}
                  onSelect={handleNodeClick}
                />
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
