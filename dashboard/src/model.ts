import registry from "./registry.json";
export const groups = registry.categories;
export const metrics = groups.flatMap((g) => g.metrics);
export function metric(id: string) {
  return metrics.find((m) => m.id === id);
}
export type Turn = {
  id: string;
  speaker: "caller" | "bot";
  text: string;
  timestamp_ms: number;
  end?: number;
  audio?: string;
  event?: string;
  clarification?: {
    day: string;
    kind: "misunderstanding" | "repeat";
    resolved: boolean;
  };
  phrase?: string;
  source?: string;
  heard?: string;
};
export type Finding = {
  id: string;
  severity: "Critical" | "High" | "Medium";
  turn: string;
  reason: string;
};
export type Sample = number | [number, number] | { values: number[] } | null;
export type Call = {
  locale?: "en-US" | "de-DE";
  id: string;
  batch?: string;
  date: string;
  scenario?: string;
  environment?: string;
  version?: string;
  variant?: string;
  caseId?: number;
  execution: string;
  botTurns?: number;
  error?: string;
  outcome?: "completed" | "partial" | "failed";
  turns: Turn[];
  safetyReviewed?: boolean;
  findings: Finding[];
  judge: string;
  citations: string[];
  samples: Record<string, Sample>;
  demo: boolean;
};
export function series(prefix: string, ...items: Sample[]) {
  return Object.fromEntries(
    items.map((item, i) => [
      prefix + "-" + String(i + 1).padStart(3, "0"),
      item,
    ]),
  );
}
