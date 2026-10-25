"use client";

import React, { useState, useMemo } from "react";
import { CanvasNodeData, NodeConnection } from "./types";
import { WorkflowNode } from "./WorkflowNode";
import { ConnectorWires } from "./ConnectorWires";
import { ZoomIn, ZoomOut, Maximize2, Sparkles, FolderCode } from "lucide-react";

interface WorkflowCanvasProps {
  run: any;
  steps: any[];
  selectedNodeId: string | null;
  onSelectNode: (nodeId: string) => void;
}

export function WorkflowCanvas({
  run,
  steps = [],
  selectedNodeId,
  onSelectNode,
}: WorkflowCanvasProps) {
  const [zoom, setZoom] = useState(1);
  const [pan, setPan] = useState({ x: 0, y: 0 });

  // Map backend steps to nodes and dynamic sub-agent layout
  const { nodes, connections, nodeRects } = useMemo(() => {
    const isRunning = run?.status === "RUNNING";
    const isSuccess = run?.status === "SUCCESS";
    const isRolledBack = run?.status === "ROLLED_BACK";
    const isFailed = run?.status === "FAILED";
    const isWaitingApproval = run?.status === "WAITING_APPROVAL";

    // 1. Identify completed steps by nodeName
    const stepMap = new Map<string, any>();
    steps.forEach((s) => {
      stepMap.set(s.nodeName, s);
    });

    const indexerStep = stepMap.get("codebase_indexer");
    const supervisorStep = stepMap.get("supervisor") || stepMap.get("planner");
    const coderStep = stepMap.get("coder");
    const reviewerStep = stepMap.get("reviewer");
    const approvalStep = stepMap.get("approval");
    const testerStep = stepMap.get("tester");

    // Check for dynamic subagents in supervisor details or steps
    let subagentsList: any[] = [];
    if (supervisorStep?.details?.subagents?.length) {
      subagentsList = supervisorStep.details.subagents;
    } else {
      // Check for subagent: steps
      steps.forEach((s) => {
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

    const hasSubagents = subagentsList.length > 0;
    const nodeList: CanvasNodeData[] = [];
    const connList: NodeConnection[] = [];
    const rects: Record<string, { x: number; y: number; width: number; height: number }> = {};

    const NODE_WIDTH = 280;
    const NODE_HEIGHT = 110;
    const CENTER_X = 420;

    // --- NODE 1: Codebase Intelligence ---
    let indexerStatus: CanvasNodeData["status"] = "idle";
    if (indexerStep) indexerStatus = "completed";
    else if (isRunning) indexerStatus = "running";

    const indexerNode: CanvasNodeData = {
      id: "node_indexer",
      type: "indexer",
      title: "Codebase Intelligence",
      subtitle: "AST & File Tree Exploration",
      status: indexerStatus,
      iconName: "FolderTree",
      colorScheme: "cyan",
      rawStep: indexerStep,
      details: indexerStep?.details,
      metrics: {
        files: indexerStep?.details?.total_files,
        symbols: indexerStep?.details?.total_symbols,
      },
      position: { x: CENTER_X, y: 40 },
    };
    nodeList.push(indexerNode);
    rects[indexerNode.id] = { x: CENTER_X, y: 40, width: NODE_WIDTH, height: NODE_HEIGHT };

    // --- NODE 2: Lead Supervisor ---
    let supervisorStatus: CanvasNodeData["status"] = "idle";
    if (supervisorStep) supervisorStatus = "completed";
    else if (indexerStep && isRunning) supervisorStatus = "running";

    const supervisorNode: CanvasNodeData = {
      id: "node_supervisor",
      type: "supervisor",
      title: "Lead Supervisor",
      subtitle: "Task Decomposition & Fleet Plan",
      status: supervisorStatus,
      iconName: "Brain",
      colorScheme: "purple",
      rawStep: supervisorStep,
      details: supervisorStep?.details,
      metrics: {
        subagentsCount: subagentsList.length > 0 ? subagentsList.length : undefined,
      },
      position: { x: CENTER_X, y: 190 },
    };
    nodeList.push(supervisorNode);
    rects[supervisorNode.id] = { x: CENTER_X, y: 190, width: NODE_WIDTH, height: NODE_HEIGHT };

    // Connect Indexer -> Supervisor
    connList.push({
      fromId: indexerNode.id,
      toId: supervisorNode.id,
      isActive: indexerStatus === "running" || supervisorStatus === "running",
      isCompleted: supervisorStatus === "completed",
    });

    // --- SUB-AGENT NODES (BRANCHING BELOW SUPERVISOR) ---
    let currentY = 340;
    const subagentNodeIds: string[] = [];

    if (hasSubagents) {
      const count = subagentsList.length;
      const spacing = 310;
      const totalWidth = (count - 1) * spacing;
      const startX = CENTER_X - totalWidth / 2;

      subagentsList.forEach((sa, i) => {
        const subStep = stepMap.get(`subagent:${sa.id}`) || stepMap.get(sa.id);
        let saStatus: CanvasNodeData["status"] = "idle";
        if (subStep?.status === "completed") saStatus = "completed";
        else if (supervisorStatus === "completed" && isRunning && !coderStep) saStatus = "running";

        const posX = startX + i * spacing;
        const saNode: CanvasNodeData = {
          id: `node_subagent_${sa.id}`,
          type: "subagent",
          title: sa.name || `Sub-Agent: ${sa.id}`,
          subtitle: sa.role ? `${sa.role.replace("_", " ")} role` : "Specialist",
          status: saStatus,
          iconName: "Bot",
          colorScheme: i % 2 === 0 ? "indigo" : "amber",
          subagentId: sa.id,
          subagentRole: sa.role,
          details: { ...sa, ...(subStep?.details || {}) },
          position: { x: posX, y: currentY },
        };

        nodeList.push(saNode);
        rects[saNode.id] = { x: posX, y: currentY, width: NODE_WIDTH, height: NODE_HEIGHT };
        subagentNodeIds.push(saNode.id);

        // Connect Supervisor -> Sub-Agent
        connList.push({
          fromId: supervisorNode.id,
          toId: saNode.id,
          isActive: saStatus === "running",
          isCompleted: saStatus === "completed",
        });
      });

      // Shift next Y coordinate down
      currentY += 150;
    }

    // --- NODE 3: Coder Agent ---
    let coderStatus: CanvasNodeData["status"] = "idle";
    if (coderStep) coderStatus = "completed";
    else if (isRunning && (hasSubagents ? stepMap.has("subagent:agent_frontend") || stepMap.has("subagent:agent_code") : supervisorStep)) {
      coderStatus = "running";
    }

    const coderNode: CanvasNodeData = {
      id: "node_coder",
      type: "coder",
      title: "Coder Agent",
      subtitle: "Targeted Unified Git Patch",
      status: coderStatus,
      iconName: "Code2",
      colorScheme: "blue",
      rawStep: coderStep,
      details: coderStep?.details,
      metrics: {
        patchApplied: coderStep?.details?.patch_applied,
        attempt: coderStep?.details?.attempt,
      },
      position: { x: CENTER_X, y: currentY },
    };
    nodeList.push(coderNode);
    rects[coderNode.id] = { x: CENTER_X, y: currentY, width: NODE_WIDTH, height: NODE_HEIGHT };

    // Connect from Sub-Agents OR directly from Supervisor -> Coder
    if (hasSubagents) {
      subagentNodeIds.forEach((sId) => {
        connList.push({
          fromId: sId,
          toId: coderNode.id,
          isActive: coderStatus === "running",
          isCompleted: coderStatus === "completed",
        });
      });
    } else {
      connList.push({
        fromId: supervisorNode.id,
        toId: coderNode.id,
        isActive: coderStatus === "running",
        isCompleted: coderStatus === "completed",
      });
    }

    currentY += 150;

    // --- NODE 4: Security Reviewer ---
    let reviewerStatus: CanvasNodeData["status"] = "idle";
    if (reviewerStep) reviewerStatus = "completed";
    else if (coderStep && isRunning) reviewerStatus = "running";

    const reviewerNode: CanvasNodeData = {
      id: "node_reviewer",
      type: "reviewer",
      title: "Security & AST Review",
      subtitle: "Secrets & Vulnerability Scan",
      status: reviewerStatus,
      iconName: "ShieldCheck",
      colorScheme: "emerald",
      rawStep: reviewerStep,
      details: reviewerStep?.details,
      metrics: {
        score: reviewerStep?.details?.score || 100,
      },
      position: { x: CENTER_X, y: currentY },
    };
    nodeList.push(reviewerNode);
    rects[reviewerNode.id] = { x: CENTER_X, y: currentY, width: NODE_WIDTH, height: NODE_HEIGHT };

    connList.push({
      fromId: coderNode.id,
      toId: reviewerNode.id,
      isActive: reviewerStatus === "running",
      isCompleted: reviewerStatus === "completed",
    });

    currentY += 150;

    // --- NODE 5: Human-in-the-Loop Approval Gate ---
    let approvalStatus: CanvasNodeData["status"] = "idle";
    if (isWaitingApproval) approvalStatus = "waiting_approval";
    else if (approvalStep || isSuccess) approvalStatus = "completed";
    else if (reviewerStep && isRunning) approvalStatus = "running";

    const approvalNode: CanvasNodeData = {
      id: "node_approval",
      type: "approval",
      title: "HITL Risk Gate",
      subtitle: isWaitingApproval ? "User Action Required" : "Risk Evaluator Pass",
      status: approvalStatus,
      iconName: isWaitingApproval ? "ShieldAlert" : "ShieldCheck",
      colorScheme: isWaitingApproval ? "amber" : "slate",
      rawStep: approvalStep,
      details: approvalStep?.details,
      metrics: {
        riskReason: isWaitingApproval ? "Approval required to proceed" : undefined,
      },
      position: { x: CENTER_X, y: currentY },
    };
    nodeList.push(approvalNode);
    rects[approvalNode.id] = { x: CENTER_X, y: currentY, width: NODE_WIDTH, height: NODE_HEIGHT };

    connList.push({
      fromId: reviewerNode.id,
      toId: approvalNode.id,
      isActive: approvalStatus === "waiting_approval" || approvalStatus === "running",
      isCompleted: approvalStatus === "completed",
    });

    currentY += 150;

    // --- NODE 6: Docker Sandbox / PlatformIO Tester ---
    let testerStatus: CanvasNodeData["status"] = "idle";
    if (testerStep) testerStatus = isSuccess ? "completed" : "failed";
    else if (approvalStatus === "completed" && isRunning) testerStatus = "running";

    const testerNode: CanvasNodeData = {
      id: "node_tester",
      type: "tester",
      title: run?.targetType === "esp32" ? "PlatformIO & HIL" : "Docker Sandbox",
      subtitle: run?.targetType === "esp32" ? "Flash & Serial Verify" : "Pytest Test Suite",
      status: testerStatus,
      iconName: "Terminal",
      colorScheme: "slate",
      rawStep: testerStep,
      details: testerStep?.details,
      metrics: {
        testsPassed: testerStep?.details?.test_passed,
      },
      position: { x: CENTER_X, y: currentY },
    };
    nodeList.push(testerNode);
    rects[testerNode.id] = { x: CENTER_X, y: currentY, width: NODE_WIDTH, height: NODE_HEIGHT };

    connList.push({
      fromId: approvalNode.id,
      toId: testerNode.id,
      isActive: testerStatus === "running",
      isCompleted: testerStatus === "completed",
    });

    currentY += 150;

    // --- NODE 7: Workflow Outcome ---
    let outcomeStatus: CanvasNodeData["status"] = "idle";
    let outcomeTitle = "Pending";
    let outcomeSub = "Awaiting execution";

    if (isSuccess) {
      outcomeStatus = "completed";
      outcomeTitle = "Task Verified (Passed)";
      outcomeSub = "All sandbox tests passing";
    } else if (isRolledBack) {
      outcomeStatus = "rolled_back";
      outcomeTitle = "Rolled Back";
      outcomeSub = "Reset to initial git commit";
    } else if (isFailed) {
      outcomeStatus = "failed";
      outcomeTitle = "Execution Failed";
      outcomeSub = run?.errorMessage || "Attempts exhausted";
    }

    const outcomeNode: CanvasNodeData = {
      id: "node_outcome",
      type: "outcome",
      title: outcomeTitle,
      subtitle: outcomeSub,
      status: outcomeStatus,
      iconName: isSuccess ? "CheckCircle2" : isRolledBack ? "RotateCcw" : "Clock",
      colorScheme: isSuccess ? "emerald" : isRolledBack ? "rose" : "slate",
      position: { x: CENTER_X, y: currentY },
    };
    nodeList.push(outcomeNode);
    rects[outcomeNode.id] = { x: CENTER_X, y: currentY, width: NODE_WIDTH, height: NODE_HEIGHT };

    connList.push({
      fromId: testerNode.id,
      toId: outcomeNode.id,
      isActive: outcomeStatus === "running",
      isCompleted: outcomeStatus === "completed",
    });

    return { nodes: nodeList, connections: connList, nodeRects: rects };
  }, [run, steps]);

  const handleZoomIn = () => setZoom((z) => Math.min(1.5, z + 0.1));
  const handleZoomOut = () => setZoom((z) => Math.max(0.6, z - 0.1));
  const handleReset = () => {
    setZoom(1);
    setPan({ x: 0, y: 0 });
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
        className="flex-1 w-full h-full overflow-auto relative p-12 transition-transform origin-top"
        style={{
          transform: `scale(${zoom}) translate(${pan.x}px, ${pan.y}px)`,
        }}
      >
        <div className="relative min-w-[1100px] min-h-[1250px] mx-auto pb-32">
          {/* SVG Connector Wires */}
          <ConnectorWires connections={connections} nodeRects={nodeRects} />

          {/* Render All Workflow Nodes */}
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
                  onSelect={onSelectNode}
                />
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
