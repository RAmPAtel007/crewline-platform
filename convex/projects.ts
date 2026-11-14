import { v } from "convex/values";
import { mutation, query } from "./_generated/server";

// Mutation: Create a new project workspace
export const createProject = mutation({
  args: {
    name: v.string(),
    repoPath: v.string(),
    sessionId: v.string(),
    description: v.optional(v.string()),
    targetType: v.optional(v.union(v.literal("software"), v.literal("esp32"))),
    userId: v.optional(v.id("users")),
  },
  handler: async (ctx, args) => {
    const now = new Date().toISOString();
    const projectId = await ctx.db.insert("projects", {
      name: args.name.trim(),
      repoPath: args.repoPath.trim(),
      sessionId: args.sessionId.trim(),
      description: args.description,
      targetType: args.targetType || "software",
      userId: args.userId,
      createdAt: now,
      updatedAt: now,
    });
    return projectId;
  },
});

// Query: List all projects strictly scoped to the requesting user
export const listProjects = query({
  args: {
    userId: v.optional(v.id("users")),
  },
  handler: async (ctx, args) => {
    if (args.userId) {
      // Query projects strictly belonging to this authenticated user
      return await ctx.db
        .query("projects")
        .withIndex("by_userId", (q) => q.eq("userId", args.userId!))
        .order("desc")
        .collect();
    }

    // If unauthenticated / guest, return only unassigned projects
    const all = await ctx.db
      .query("projects")
      .withIndex("by_updatedAt")
      .order("desc")
      .collect();

    return all.filter((p) => !p.userId);
  },
});

// Query: Get project by sessionId
export const getProjectBySession = query({
  args: { sessionId: v.string() },
  handler: async (ctx, args) => {
    return await ctx.db
      .query("projects")
      .withIndex("by_sessionId", (q) => q.eq("sessionId", args.sessionId))
      .first();
  },
});

// Mutation: Touch project to update timestamp and optionally description
export const touchProject = mutation({
  args: {
    sessionId: v.string(),
    description: v.optional(v.string()),
  },
  handler: async (ctx, args) => {
    const project = await ctx.db
      .query("projects")
      .withIndex("by_sessionId", (q) => q.eq("sessionId", args.sessionId))
      .first();
    if (project) {
      await ctx.db.patch(project._id, {
        updatedAt: new Date().toISOString(),
        ...(args.description ? { description: args.description } : {}),
      });
    }
  },
});

// Mutation: Delete project and clean up its runs, steps, and artifacts
export const deleteProject = mutation({
  args: {
    projectId: v.id("projects"),
    userId: v.optional(v.id("users")),
  },
  handler: async (ctx, args) => {
    const project = await ctx.db.get(args.projectId);
    if (!project) return false;

    // Security check: verify project ownership
    if (project.userId && args.userId && project.userId !== args.userId) {
      throw new Error("Unauthorized: You do not have permission to delete this project.");
    }

    // Prune associated runs
    const runs = await ctx.db
      .query("runs")
      .withIndex("by_sessionId", (q) => q.eq("sessionId", project.sessionId))
      .collect();

    for (const run of runs) {
      const steps = await ctx.db
        .query("steps")
        .withIndex("by_runId", (q) => q.eq("runId", run._id))
        .collect();
      for (const step of steps) {
        await ctx.db.delete(step._id);
      }

      const artifacts = await ctx.db
        .query("artifacts")
        .withIndex("by_runId", (q) => q.eq("runId", run._id))
        .collect();
      for (const artifact of artifacts) {
        await ctx.db.delete(artifact._id);
      }

      const approvals = await ctx.db
        .query("approvals")
        .withIndex("by_runId", (q) => q.eq("runId", run._id))
        .collect();
      for (const approval of approvals) {
        await ctx.db.delete(approval._id);
      }

      await ctx.db.delete(run._id);
    }

    await ctx.db.delete(project._id);
    return true;
  },
});
