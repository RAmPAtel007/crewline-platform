export type NodeStatus = "idle" | "running" | "completed" | "waiting_approval" | "failed" | "rolled_back";

export interface CanvasNodeData {
  id: string;
  type: "indexer" | "supervisor" | "subagent" | "coder" | "reviewer" | "approval" | "tester" | "outcome";
  title: string;
  subtitle: string;
  status: NodeStatus;
  iconName: string;
  colorScheme: "cyan" | "purple" | "indigo" | "amber" | "blue" | "emerald" | "rose" | "slate";
  rawStep?: any;
  subagentId?: string;
  subagentRole?: string;
  metrics?: {
    files?: number;
    symbols?: number;
    subagentsCount?: number;
    attempt?: number;
    patchApplied?: boolean;
    testsPassed?: boolean;
    score?: number;
    riskReason?: string;
  };
  details?: any;
  position?: { x: number; y: number };
}

export interface NodeConnection {
  fromId: string;
  toId: string;
  isActive: boolean;
  isCompleted: boolean;
}
