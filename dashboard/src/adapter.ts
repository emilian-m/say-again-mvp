import { z } from "zod";
import type { Call } from "./model";
export const limits = {
  jsonBytes: 2 * 1024 * 1024,
  turns: 1000,
  citations: 1000,
  evidence: 256,
  text: 8192,
  id: 128,
};
const field = z.string().max(limits.text);
const identifier = z
  .string()
  .min(1)
  .max(limits.id)
  .refine((s) => !!s.trim());
const report = z.object({
  schema_version: z.literal(2),
  run_id: identifier,
  started_at: field,
  status: field,
  scenario_name: field.nullish(),
  error: field.nullish(),
  metrics: z.object({
    task_completion_status: z
      .enum(["completed", "partial", "failed"])
      .nullish(),
    task_completion_evidence: field.array().default([]),
    task_completion_turn_ids: identifier.array().default([]),
  }),
  transcript: z.object({
    turns: z.array(
      z.object({
        id: identifier,
        speaker: z.enum(["caller", "bot"]),
        timestamp_ms: z.number().nonnegative(),
        text: field,
        audio_file: field.nullish(),
        sut_transcription: field.nullish(),
      }),
    ),
  }),
});
// Only explicitly supplied recording URLs may reach the player.
export function fromV2(
  input: unknown,
  recordings = new Map<string, string>(),
): Call {
  // Bound raw JSON before decoding and collections before Zod visits entries.
  if (typeof input === "string") {
    if (
      input.length > limits.jsonBytes ||
      new TextEncoder().encode(input).length > limits.jsonBytes
    )
      throw new RangeError("Report exceeds JSON size limit");
    input = JSON.parse(input);
  }
  const raw = input as {
    transcript?: { turns?: unknown };
    metrics?: {
      task_completion_evidence?: unknown;
      task_completion_turn_ids?: unknown;
    };
  };
  function bound(items: unknown, limit: number) {
    if (Array.isArray(items) && items.length > limit)
      throw new RangeError("Report collection exceeds limit of " + limit);
  }
  bound(raw?.transcript?.turns, limits.turns);
  bound(raw?.metrics?.task_completion_evidence, limits.evidence);
  bound(raw?.metrics?.task_completion_turn_ids, limits.citations);
  const r = report.parse(input),
    m = r.metrics,
    turns = r.transcript.turns.map((t) => ({
      ...t,
      heard: t.sut_transcription ?? undefined,
      audio: t.audio_file ? recordings.get(t.audio_file) : undefined,
    }));
  const ids = new Set(turns.map((t) => t.id));
  if (ids.size !== turns.length) throw new Error("Duplicate turn ID");
  const citations = m.task_completion_turn_ids;
  const outcome =
    r.status === "completed" &&
    citations.length &&
    citations.every((id) => ids.has(id)) &&
    m.task_completion_evidence.some((e) => e.trim())
      ? (m.task_completion_status ?? undefined)
      : undefined;
  const success = Number(outcome === "completed");
  return {
    demo: false,
    id: r.run_id,
    date: r.started_at.slice(0, 10),
    scenario: r.scenario_name ?? undefined,
    execution: r.status,
    error: r.error ?? undefined,
    turns,
    outcome,
    judge: m.task_completion_evidence.join(" "),
    citations,
    findings: [],
    samples: outcome ? { "TASK-001": success, "TASK-002": [success, 1] } : {},
  };
}
