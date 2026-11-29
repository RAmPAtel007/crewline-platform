export type NodeStatus = "idle" | "running" | "completed" | "waiting_approval" | "failed" | "rolled_back";

export interface CanvasNodeData {
  id: string;
  type: "prompt" | "guardrail" | "indexer" | "supervisor" | "research" | "subagent" | "coder" | "reviewer" | "approval" | "tester" | "outcome" | "convergence";
  title: string;
  subtitle: string;
  status: NodeStatus;
  iconName: string;
  colorScheme: "cyan" | "purple" | "indigo" | "amber" | "blue" | "emerald" | "rose" | "slate" | "violet";
  rawStep?: any;
  runId?: string;
  turnNumber?: number;
  subagentId?: string;
  subagentRole?: string;
  metrics?: {
    files?: number;
    symbols?: number;
    subagentsCount?: number;
    totalStreams?: number;
    attempt?: number;
    patchApplied?: boolean;
    testsPassed?: boolean;
    score?: number;
    riskReason?: string;
    toolCalls?: number;
    revision?: number;
  };
  details?: any;
  position?: { x: number; y: number };
}

export interface NodeConnection {
  fromId: string;
  toId: string;
  isActive: boolean;
  isCompleted: boolean;
  isCrossTurn?: boolean;
  label?: string;
  gutterX?: number;
}