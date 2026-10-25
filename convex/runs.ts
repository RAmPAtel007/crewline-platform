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
      v.literal("WAITING_APPROVAL")
    ),
    attempts: v.optional(v.number()),
    appliedPatch: v.optional(v.string()),
    testOutput: v.optional(v.string()),
    errorMessage: v.optional(v.string()),
    totalCost: v.optional(v.number()),
    totalTokens: v.optional(v.number()),
    completedAt: v.optional(v.string()),
  },
  handler: async (ctx, args) => {
    const { runId, ...fields } = args;
    await ctx.db.patch(runId, fields);
  },
});

// Query: Get a specific run with its details
export const getRun = query({
  args: { runId: v.id("runs") },
  handler: async (ctx, args) => {
    return await ctx.db.get(args.runId);
  },
});

// Query: List all runs (for Dashboard live feed)
export const listRuns = query({
  args: {},
  handler: async (ctx) => {
    return await ctx.db.query("runs").order("desc").take(50);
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
