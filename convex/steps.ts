import { v } from "convex/values";
import { mutation, query } from "./_generated/server";

// Mutation: Add step record during LangGraph execution
export const addStep = mutation({
  args: {
    runId: v.id("runs"),
    stepNumber: v.number(),
    nodeName: v.string(),
    status: v.string(),
    details: v.any(),
    timestamp: v.string(),
  },
  handler: async (ctx, args) => {
    return await ctx.db.insert("steps", {
      runId: args.runId,
      stepNumber: args.stepNumber,
      nodeName: args.nodeName,
      status: args.status,
      details: args.details,
      timestamp: args.timestamp,
    });
  },
});

// Query: Get all steps for a run ordered by step number
export const getStepsByRun = query({
  args: { runId: v.id("runs") },
  handler: async (ctx, args) => {
    return await ctx.db
      .query("steps")
      .withIndex("by_runId", (q) => q.eq("runId", args.runId))
      .collect();
  },
});

// Query: Get all steps for multiple runs (e.g. for an entire workspace session)
export const getStepsByRunIds = query({
  args: { runIds: v.array(v.id("runs")) },
  handler: async (ctx, args) => {
    if (args.runIds.length === 0) return [];
    const results = await Promise.all(
      args.runIds.map((runId) =>
        ctx.db
          .query("steps")
          .withIndex("by_runId", (q) => q.eq("runId", runId))
          .collect()
      )
    );
    return results.flat();
  },
});
