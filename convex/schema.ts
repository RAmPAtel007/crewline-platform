import { defineSchema, defineTable } from "convex/server";
import { v } from "convex/values";

export default defineSchema({
  runs: defineTable({
    taskDescription: v.string(),
    repoUrl: v.string(),
    targetType: v.union(v.literal("software"), v.literal("esp32")),
    status: v.union(
      v.literal("PENDING"),
      v.literal("RUNNING"),
      v.literal("SUCCESS"),
      v.literal("FAILED"),
      v.literal("ROLLED_BACK"),
      v.literal("WAITING_APPROVAL"),
      v.literal("CANCELLED")
    ),
    attempts: v.number(),
    maxAttempts: v.number(),
    modelName: v.string(),
    appliedPatch: v.optional(v.string()),
    testOutput: v.optional(v.string()),
    errorMessage: v.optional(v.string()),
    totalCost: v.optional(v.number()),
    totalTokens: v.optional(v.number()),
    sessionId: v.optional(v.string()),
    sessionTurn: v.optional(v.number()),
    commitSha: v.optional(v.string()),
    taskStreams: v.optional(v.any()),
    createdAt: v.string(),
    completedAt: v.optional(v.string()),
  })
    .index("by_status", ["status"])
    .index("by_sessionId", ["sessionId"]),

  steps: defineTable({
    runId: v.id("runs"),
    stepNumber: v.number(),
    nodeName: v.string(),
    status: v.string(),
    details: v.any(),
    timestamp: v.string(),
  }).index("by_runId", ["runId"]),

  artifacts: defineTable({
    runId: v.id("runs"),
    stepId: v.optional(v.id("steps")),
    artifactType: v.string(),
    content: v.string(),
    filePath: v.optional(v.string()),
    createdAt: v.string(),
  }).index("by_runId", ["runId"]),

  approvals: defineTable({
    runId: v.id("runs"),
    riskLevel: v.string(),
    reason: v.string(),
    status: v.union(v.literal("PENDING"), v.literal("APPROVED"), v.literal("REJECTED")),
    reviewedBy: v.optional(v.string()),
    createdAt: v.string(),
    resolvedAt: v.optional(v.string()),
  }).index("by_runId", ["runId"]),

  projects: defineTable({
    name: v.string(),
    repoPath: v.string(),
    sessionId: v.string(),
    description: v.optional(v.string()),
    targetType: v.optional(v.union(v.literal("software"), v.literal("esp32"))),
    createdAt: v.string(),
    updatedAt: v.string(),
  })
    .index("by_sessionId", ["sessionId"])
    .index("by_updatedAt", ["updatedAt"]),
});
