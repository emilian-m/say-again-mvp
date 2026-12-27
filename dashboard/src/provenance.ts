import type { Call } from "./model";
import { metric } from "./model";
import { value } from "./analytics";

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
