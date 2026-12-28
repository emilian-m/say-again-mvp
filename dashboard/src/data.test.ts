import { resolveMetric } from "./provenance";
import { outcomeCategory } from "./analytics";
import { test, expect } from "vitest";
import { generate } from "./synthetic";
import { value, select, affected, matched, change } from "./analytics";
import { groups, metrics } from "./model";
import { fromV2 } from "./adapter";
const calls = generate();
test("reproducible, complete coverage", () => {
  expect(calls).toEqual(generate());
  expect(new Set(calls.map((c) => c.id)).size).toBe(250);
  expect(groups).toHaveLength(12);
  expect(metrics).toHaveLength(96);
  for (const m of metrics) {
    const data = m.id === "COST-002" ? calls.filter((c) => c.outcome) : calls;
    if (["SEC-002", "SEC-003", "SEC-006", "SEC-007"].includes(m.id)) {
      expect(value(data, m.id), m.id).toBeNull();
    } else expect(Number.isFinite(value(data, m.id)), m.id).toBe(true);
  }
});
test("rates reconcile to filtered evidence and exclude unknown outcomes", () => {
  for (const data of [
    calls,
    select(calls, {
      version: "v1.1",
      scenario: "Cancel an appointment",
      from: "2026-06-02",
      to: "2026-06-09",
    }),
  ]) {
    const valid = data.filter((c) => c.outcome);
    const repeats = valid.filter((c) =>
      c.turns.some((t) => t.event?.toLowerCase().includes("repetition")),
    );
    expect(affected(data, "EFFORT-008")).toEqual(repeats);
    expect(value(data, "EFFORT-008")).toBe(
      (100 * repeats.length) / valid.length,
    );
    expect(value(data, "TASK-002")).toBe(
      (100 * valid.filter((c) => c.outcome === "completed").length) /
        valid.length,
    );
  }
  for (const c of calls) {
    const ids = c.turns.map((t) => t.id);
    for (const id of [
      ...c.citations,
      ...c.findings.map((f) => f.turn),
      ...c.turns.map((t) => t.source).filter(Boolean),
    ])
      expect(ids).toContain(id);
    if (!c.outcome) expect(value([c], "TASK-002")).toBeNull();
  }
});
test("pool edits before dividing and compare matched pairs only", () => {
  const pairs = matched(calls, "ROBUST-001", "Train");
  expect(pairs.length).toBeGreaterThan(0);
  for (const { base, test } of pairs) {
    expect(base.environment).toBe("Quiet");
    expect([base.scenario, base.version, base.caseId]).toEqual([
      test.scenario,
      test.version,
      test.caseId,
    ]);
  }
  expect(
    value(select(calls, { environment: "Train" }), "ROBUST-001"),
  ).toBeNull();
  const data = calls.slice(0, 2).map((c, i) => ({
    ...c,
    samples: { "UNDER-001": [1, i ? 9 : 1] as [number, number] },
  }));
  expect(value(data, "UNDER-001")).toBe(20);
  expect(change("EFFORT-008", 10, 5)?.label).toBe("Improved");
  expect(change("TASK-002", 0, 10)?.relative).toBeNull();
});
test("v2 requires judgment evidence and never infers latency from zero defaults", () => {
  const report = {
    schema_version: 2,
    run_id: "r",
    started_at: "2026-06-01",
    status: "completed",
    metrics: { task_completion_status: "completed", duration_ms: 0 },
    transcript: {
      turns: [{ id: "a", timestamp_ms: 0, text: "OK", speaker: "bot" }],
    },
  };
  expect(value([fromV2(report)], "TASK-002")).toBeNull();
  expect(value([fromV2(report)], "PERF-006")).toBeNull();
  expect(
    value(
      [
        fromV2({
          ...report,
          metrics: {
            ...report.metrics,
            task_completion_turn_ids: ["a"],
            task_completion_evidence: ["OK"],
          },
        }),
      ],
      "TASK-002",
    ),
  ).toBe(100);
});

test("positive terminal timers are measured independently of task evidence", () => {
  const report = {
    schema_version: 2,
    run_id: "timer",
    started_at: "2026-01-01",
    status: "completed",
    stage: "finished",
    ended_at: "2026-01-01T10:00:00Z",
    transcript: { turns: [] },
    metrics: { duration_ms: 25, judge_duration_ms: 0, total_duration_ms: 40 },
  };
  expect(fromV2(report).samples).toEqual({ "PERF-001": 25, "PERF-003": 40 });
  expect(fromV2({ ...report, status: "timeout" }).samples).toEqual({});
  expect(fromV2({ ...report, stage: "judge" }).samples).toEqual({});
  expect(fromV2({ ...report, ended_at: null }).samples).toEqual({
    "PERF-001": 25,
  });
});

const judged = {
  schema_version: 2,
  run_id: "example",
  status: "completed",
  stage: "finished",
  started_at: "2026-01-01",
  metrics: {
    task_completion_status: "completed",
    task_completion_evidence: ["Termin bestätigt"],
    task_completion_turn_ids: ["b"],
    iteration_count: 1,
    misunderstood_phrase_count: 0,
  },
  transcript: {
    turns: [
      {
        speaker: "caller",
        state: "sent",
        text: "Termin?",
        timestamp_ms: 0,
        id: "a",
      },
      {
        speaker: "bot",
        state: "received",
        text: "Termin bestätigt",
        timestamp_ms: 1000,
        id: "b",
      },
    ],
  },
};
test("measured effort takes priority, including judged zero and unavailable counts", () => {
  const run = fromV2(judged);
  expect(run.samples).toMatchObject({ "EFFORT-001": 0, "EFFORT-009": 1 });
  for (const id of ["EFFORT-001", "EFFORT-009"]) {
    expect(resolveMetric([run], calls, id).source).toBe("Measured");
    const missing = fromV2({
      ...judged,
      metrics: {
        ...judged.metrics,
        iteration_count: 0,
        misunderstood_phrase_count: null,
      },
    });
    expect(resolveMetric([missing], calls, id).source).toBe("Unavailable");
  }
  expect(
    fromV2({
      ...judged,
      metrics: { ...judged.metrics, misunderstood_phrase_count: 1 },
    }).samples["EFFORT-001"],
  ).toBe(1);
  expect(fromV2({ ...judged, status: "evaluation_error" }).samples).toEqual({});
});
test("unpaired bot turns and generated callers cannot establish complete exchanges", () => {
  const [caller, bot] = judged.transcript.turns;
  for (const turns of [
    [bot],
    [{ ...caller, state: "generated" }, bot],
    [bot, caller],
  ]) {
    const run = fromV2({ ...judged, transcript: { turns } });
    expect(run.botTurns).toBe(1);
    expect(run.samples["EFFORT-009"]).toBeUndefined();
  }
});
test("redaction placeholders alone cannot establish task support", () => {
  const evidence = (text: string) =>
    fromV2({
      ...judged,
      metrics: { ...judged.metrics, task_completion_evidence: [text] },
    });
  expect(evidence(" [redacted] [REDACTED] ").outcome).toBeUndefined();
  expect(evidence("Termin [redacted]").outcome).toBe("completed");
  expect(
    fromV2({
      ...judged,
      transcript: {
        turns: [{ ...judged.transcript.turns[1], text: "[redacted]" }],
      },
    }).outcome,
  ).toBeUndefined();
});
test("execution categories keep technical and judgment failures separate from task failure", () => {
  for (const [status, category] of Object.entries({
    timeout: "Technical failure",
    execution_error: "Technical failure",
    caller_error: "Technical failure",
    evaluation_error: "Evaluation error",
    evaluation_timeout: "Evaluation error",
    interrupted: "Incomplete",
    running: "Incomplete",
  })) {
    expect(outcomeCategory(fromV2({ ...judged, status }))).toBe(category);
  }
  expect(
    outcomeCategory(
      fromV2({
        ...judged,
        metrics: { ...judged.metrics, task_completion_status: "failed" },
      }),
    ),
  ).toBe("failed");
});

test("localized calls preserve matched outcomes, repetition and recovery evidence", () => {
  const german = generate(54127, "de-DE");
  expect(german[0].turns[0].text).toContain("Guten Tag");
  expect(calls[0].turns[0].text).toContain("Good morning");
  for (const [i, call] of calls.entries()) {
    expect(call.outcome).toBe(german[i].outcome);
    expect(call.citations).toEqual(german[i].citations);
    for (const id of ["EFFORT-008", "REC-001", "REC-002", "TASK-002"])
      expect(call.samples[id]).toEqual(german[i].samples[id]);
  }
});

test("task results require exclusively receptionist citations", () => {
  for (const ids of [["a"], ["a", "b"]]) {
    const run = fromV2({
      ...judged,
      metrics: { ...judged.metrics, task_completion_turn_ids: ids },
    });
    expect(run.outcome).toBeUndefined();
    expect(run.samples["TASK-002"]).toBeUndefined();
  }
});
test("imported transcript locale follows configuration and sanitized scenario names", () => {
  const german = { ...judged, scenario_name: "de_clear_formal_reschedule" };
  expect(fromV2(german).locale).toBe("de-DE");
  expect(fromV2({ ...german, configuration: { locale: "en-US" } }).locale).toBe(
    "en-US",
  );
});
