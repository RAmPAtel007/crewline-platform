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
    userId: v.optional(v.id("users")),
    createdAt: v.string(),
    completedAt: v.optional(v.string()),
  })
    .index("by_status", ["status"])
    .index("by_sessionId", ["sessionId"])
    .index("by_userId", ["userId"]),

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
    userId: v.optional(v.id("users")),
    createdAt: v.string(),
    updatedAt: v.string(),
  })
    .index("by_sessionId", ["sessionId"])
    .index("by_updatedAt", ["updatedAt"])
    .index("by_userId", ["userId"]),

  users: defineTable({
    email: v.string(),
    name: v.string(),
    passwordHash: v.optional(v.string()),
    salt: v.optional(v.string()),
    avatarUrl: v.optional(v.string()),
    provider: v.union(v.literal("credentials"), v.literal("google")),
    googleId: v.optional(v.string()),
    createdAt: v.string(),
    lastLoginAt: v.string(),
  })
    .index("by_email", ["email"])
    .index("by_googleId", ["googleId"]),

  userSessions: defineTable({
    userId: v.id("users"),
    token: v.string(),
    expiresAt: v.string(),
    createdAt: v.string(),
  })
    .index("by_token", ["token"])
    .index("by_userId", ["userId"]),

  // Liveness pings from the backend for runs it is executing or has queued.
  // Kept apart from `runs` so frequent heartbeat writes don't re-trigger the
  // UI's reactive run queries. A run with no row here is never auto-failed.
  runHeartbeats: defineTable({
    runId: v.id("runs"),
    workerId: v.string(),
    lastHeartbeatAt: v.number(),
  })
    .index("by_runId", ["runId"])
    .index("by_lastHeartbeatAt", ["lastHeartbeatAt"]),
});
