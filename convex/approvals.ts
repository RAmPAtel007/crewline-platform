import { v } from "convex/values";
import { mutation, query } from "./_generated/server";

export const createApproval = mutation({
  args: {
    runId: v.id("runs"),
    reason: v.string(),
    riskLevel: v.string(),
  },
  handler: async (ctx, args) => {
    return await ctx.db.insert("approvals", {
      runId: args.runId,
      riskLevel: args.riskLevel,
      reason: args.reason,
      status: "PENDING",
      createdAt: new Date().toISOString(),
    });
  },
});

export const getApprovalByRun = query({
  args: { runId: v.id("runs") },
  handler: async (ctx, args) => {
    return await ctx.db
      .query("approvals")
      .withIndex("by_runId", (q) => q.eq("runId", args.runId))
      .first();
  },
});

export const resolveApproval = mutation({
  args: {
    runId: v.id("runs"),
    status: v.union(v.literal("APPROVED"), v.literal("REJECTED")),
  },
  handler: async (ctx, args) => {
    const approval = await ctx.db
      .query("approvals")
      .withIndex("by_runId", (q) => q.eq("runId", args.runId))
      .first();
    if (approval) {
      await ctx.db.patch(approval._id, {
        status: args.status,
        resolvedAt: new Date().toISOString(),
      });
    }
  },
});
