import { v } from "convex/values";
import { mutation, query } from "./_generated/server";

// Mutation: Create a new run
export const createRun = mutation({
  args: {
    taskDescription: v.string(),
    repoUrl: v.string(),
    targetType: v.union(v.literal("software"), v.literal("esp32")),
    maxAttempts: v.number(),
    modelName: v.string(),
    sessionId: v.optional(v.string()),
    sessionTurn: v.optional(v.number()),
    commitSha: v.optional(v.string()),
    taskStreams: v.optional(v.any()),
    userId: v.optional(v.id("users")),
  },
  handler: async (ctx, args) => {
    const runId = await ctx.db.insert("runs", {
      taskDescription: args.taskDescription,
      repoUrl: args.repoUrl,
      targetType: args.targetType,
      status: "PENDING",
      attempts: 0,
      maxAttempts: args.maxAttempts,
      modelName: args.modelName,
      sessionId: args.sessionId,
      sessionTurn: args.sessionTurn,
      commitSha: args.commitSha,
      taskStreams: args.taskStreams,
      userId: args.userId,
      createdAt: new Date().toISOString(),
    });
    return runId;
  },
});

// Mutation: Update run status and results
export const updateRunStatus = mutation({
  args: {
    runId: v.id("runs"),
    status: v.union(
      v.literal("PENDING"),
      v.literal("RUNNING"),
      v.literal("SUCCESS"),
      v.literal("FAILED"),
      v.literal("ROLLED_BACK"),
      v.literal("WAITING_APPROVAL"),
      v.literal("CANCELLED")
    ),
    attempts: v.optional(v.number()),
    appliedPatch: v.optional(v.string()),
    testOutput: v.optional(v.string()),
    errorMessage: v.optional(v.string()),
    totalCost: v.optional(v.number()),
    totalTokens: v.optional(v.number()),
    commitSha: v.optional(v.string()),
    taskStreams: v.optional(v.any()),
    completedAt: v.optional(v.string()),
  },
  handler: async (ctx, args) => {
    const { runId, ...fields } = args;
    await ctx.db.patch(runId, fields);
  },
});

// Mutation: Cancel/Stop an active run
export const cancelRun = mutation({
  args: {
    runId: v.id("runs"),
    errorMessage: v.optional(v.string()),
  },
  handler: async (ctx, args) => {
    await ctx.db.patch(args.runId, {
      status: "CANCELLED",
      errorMessage: args.errorMessage || "Execution stopped by user",
      completedAt: new Date().toISOString(),
    });
  },
});

// Query: Get a specific run with its details
export const getRun = query({
  args: { runId: v.id("runs") },
  handler: async (ctx, args) => {
    return await ctx.db.get(args.runId);
  },
});

// Query: List all runs (for Dashboard live feed, user-scoped if authenticated)
export const listRuns = query({
  args: {
    userId: v.optional(v.id("users")),
  },
  handler: async (ctx, args) => {
    if (args.userId) {
      return await ctx.db
        .query("runs")
        .withIndex("by_userId", (q) => q.eq("userId", args.userId))
        .order("desc")
        .take(50);
    }
    const runs = await ctx.db.query("runs").order("desc").take(50);
    return runs.filter((r) => !r.userId);
  },
});

// Query: List runs for a specific continuous workspace session
export const listRunsBySession = query({
  args: { sessionId: v.string() },
  handler: async (ctx, args) => {
    return await ctx.db
      .query("runs")
      .withIndex("by_sessionId", (q) => q.eq("sessionId", args.sessionId))
      .order("asc")
      .collect();
  },
});

// Mutation: Revert session by pruning runs and steps after targetTurn
export const revertSessionToTurn = mutation({
  args: {
    sessionId: v.string(),
    targetTurn: v.number(),
  },
  handler: async (ctx, args) => {
    const sessionRuns = await ctx.db
      .query("runs")
      .withIndex("by_sessionId", (q) => q.eq("sessionId", args.sessionId))
      .collect();

    // Select all runs belonging to turns after targetTurn
    const runsToDelete = sessionRuns.filter(
      (r) => r.sessionTurn !== undefined && r.sessionTurn > args.targetTurn
    );

    for (const run of runsToDelete) {
      // 1. Delete associated steps
      const steps = await ctx.db
        .query("steps")
        .withIndex("by_runId", (q) => q.eq("runId", run._id))
        .collect();
      for (const step of steps) {
        await ctx.db.delete(step._id);
      }

      // 2. Delete associated artifacts
      const artifacts = await ctx.db
        .query("artifacts")
        .withIndex("by_runId", (q) => q.eq("runId", run._id))
        .collect();
      for (const artifact of artifacts) {
        await ctx.db.delete(artifact._id);
      }

      // 3. Delete associated approvals
      const approvals = await ctx.db
        .query("approvals")
        .withIndex("by_runId", (q) => q.eq("runId", run._id))
        .collect();
      for (const approval of approvals) {
        await ctx.db.delete(approval._id);
      }

      // 4. Delete the run document
      await ctx.db.delete(run._id);
    }

    return {
      deletedRunsCount: runsToDelete.length,
      remainingRunsCount: sessionRuns.length - runsToDelete.length,
    };
  },
});
