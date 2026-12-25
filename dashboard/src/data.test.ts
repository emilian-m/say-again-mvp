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
      scenario: "Termin absagen",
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
