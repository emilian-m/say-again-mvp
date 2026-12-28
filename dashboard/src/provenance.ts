import type { Call } from "./model";
import { metric } from "./model";
import { safetyCoverage, select, value, type Filter } from "./analytics";

export const modes = ["Hybrid", "Measured only", "Simulated only"] as const;
export type Mode = (typeof modes)[number];

// Supported mappings stay reserved even when an individual judgment or timer is absent.
const mapped = new Set([
  "EFFORT-001",
  "EFFORT-009",
  "TASK-001",
  "TASK-002",
  "PERF-001",
  "PERF-002",
  "PERF-003",
]);

export function resolveMetric(data: Call[], examples: Call[], id: string) {
  const available = data.length > 0 && value(data, id) != null;
  const illustrative =
    !available &&
    !mapped.has(id) &&
    metric(id) &&
    examples.length &&
    value(examples, id) != null;
  const calls = illustrative ? examples : data;
  const source =
    illustrative || available
      ? calls[0]?.demo
        ? "Simulated"
        : "Measured"
      : "Unavailable";
  return { calls, source };
}

export function dashboardData(
  calls: Call[],
  f: Filter,
  mode: Mode,
  dataset: Call[],
  run?: Call,
  scripted = false,
) {
  const data = select(calls, f).sort(
    (a, b) => b.date.localeCompare(a.date) || b.id.localeCompare(a.id),
  );
  const failed = run && (run.execution !== "completed" || !!run.error);
  const active = Object.values(f).filter(Boolean).length;
  const examples =
    mode === "Hybrid" && !active && !failed && (scripted || run?.outcome)
      ? dataset
      : [];
  const sources = new Map<string, ReturnType<typeof resolveMetric>>();
  function resolve(key: string) {
    if (!sources.has(key)) sources.set(key, resolveMetric(data, examples, key));
    return sources.get(key)!;
  }
  return {
    data,
    active,
    failed,
    examples,
    resolve,
    demo: calls.some((c) => c.demo) || examples.length > 0,
    judged: data.filter((c) => c.outcome).length,
    reviewed: safetyCoverage(data),
  };
}
