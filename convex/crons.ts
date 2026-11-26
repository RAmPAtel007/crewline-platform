import { cronJobs } from "convex/server";
import { internal } from "./_generated/api";

const crons = cronJobs();

// Safety net for when the backend dies and never comes back: runs whose
// heartbeat is older than 15 minutes are marked FAILED so the UI stops
// showing them as running.
crons.interval(
  "fail runs whose backend stopped heartbeating",
  { minutes: 5 },
  internal.runs.failStaleRuns,
  { staleAfterMs: 15 * 60 * 1000 },
);

export default crons;
