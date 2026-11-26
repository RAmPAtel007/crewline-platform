import { v } from "convex/values";
import { internalMutation, mutation, query } from "./_generated/server";
import { internal } from "./_generated/api";

const HEARTBEAT_BATCH_LIMIT = 100;
const STALE_SWEEP_BATCH = 100;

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

// Mutation: Backend liveness ping for runs it is executing or has queued.
// Upserts one runHeartbeats row per run; unknown run ids are skipped.
export const recordHeartbeats = mutation({
  args: {
    runIds: v.array(v.id("runs")),
    workerId: v.string(),
  },
  handler: async (ctx, args) => {
    const now = Date.now();
    let recorded = 0;
    for (const runId of args.runIds.slice(0, HEARTBEAT_BATCH_LIMIT)) {
      const run = await ctx.db.get("runs", runId);
      if (!run) continue;
      const existing = await ctx.db
        .query("runHeartbeats")
        .withIndex("by_runId", (q) => q.eq("runId", runId))
        .unique();
      if (existing) {
        await ctx.db.patch("runHeartbeats", existing._id, {
          lastHeartbeatAt: now,
          workerId: args.workerId,
        });
      } else {
        await ctx.db.insert("runHeartbeats", {
          runId,
          workerId: args.workerId,
          lastHeartbeatAt: now,
        });
      }
      recorded++;
    }
    return { recorded };
  },
});

// Internal mutation (cron): fail RUNNING/PENDING runs whose backend stopped
// heartbeating, and clear heartbeat rows that are stale or belong to finished
// or deleted runs. Runs that never sent a heartbeat are left untouched.
export const failStaleRuns = internalMutation({
  args: { staleAfterMs: v.number() },
  handler: async (ctx, args) => {
    const now = Date.now();
    const cutoff = now - args.staleAfterMs;
    const stale = await ctx.db
      .query("runHeartbeats")
      .withIndex("by_lastHeartbeatAt", (q) => q.lt("lastHeartbeatAt", cutoff))
      .take(STALE_SWEEP_BATCH);

    let failed = 0;
    for (const heartbeat of stale) {
      const run = await ctx.db.get("runs", heartbeat.runId);
      if (run && (run.status === "RUNNING" || run.status === "PENDING")) {
        const minutes = Math.round((now - heartbeat.lastHeartbeatAt) / 60000);
        await ctx.db.patch("runs", run._id, {
          status: "FAILED",
          errorMessage: `Backend stopped responding: no heartbeat for ${minutes} minutes.`,
          completedAt: new Date(now).toISOString(),
        });
        failed++;
      }
      await ctx.db.delete("runHeartbeats", heartbeat._id);
    }

    if (stale.length === STALE_SWEEP_BATCH) {
      await ctx.scheduler.runAfter(0, internal.runs.failStaleRuns, args);
    }
    return { checked: stale.length, failed };
  },
});
