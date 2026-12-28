import { fromV2, limits } from "./adapter";
import { test, expect } from "vitest";
import { generate, recoveryEvidence } from "./synthetic";
import {
  affected,
  batchPairs,
  compare,
  matched,
  select,
  value,
  safetyCoverage,
} from "./analytics";
import type { Call } from "./model";

const data = generate();
const a = data.slice(0, 125),
  b = data.slice(125);
test("P1-01: compare shared evidence per metric, even with asymmetric failures", () => {
  const pairs = batchPairs(a, b);
  expect(pairs).toHaveLength(125);
  expect(compare(pairs, "TASK-002").n).toBe(116);
  expect(compare(pairs, "EFFORT-008").n).toBe(116);
  expect(compare(pairs, "critical").n).toBe(116);
  expect(compare(pairs, "total").n).toBe(125);
  const filter = {
    scenario: "Book an appointment",
    environment: "Railway station",
  };
  const subset = batchPairs(select(a, filter), select(b, filter));
  const result = compare(subset, "TASK-002");
  expect(result.n).toBe(3);
  const clean = subset.filter((p) => p.base.outcome && p.test.outcome);
  expect(result.right).toBe(
    (100 * clean.filter((p) => p.test.outcome === "completed").length) / 3,
  );
  expect(compare(clean, "TASK-002")).toEqual({ ...result, excluded: 0 });
  expect(result.excluded).toBe(2);
  expect(compare([], "TASK-002")).toEqual({
    left: null,
    right: null,
    n: 0,
    excluded: 0,
  });
  expect(batchPairs([a[0], a[0]], b)).toHaveLength(0);
});
test("P1-02: no assessment differs from reviewed with no findings", () => {
  for (const execution of ["Technical failure", "Incomplete"]) {
    const unknown = select(data, { execution });
    expect(unknown.length).toBeGreaterThan(0);
    expect(value(unknown, "critical")).toBeNull();
    expect(safetyCoverage(unknown)).toBe(0);
  }
  const clean = data.find((c) => c.safetyReviewed && !c.findings.length)!;
  const incident = data.find((c) =>
    c.findings.some((f) => f.severity === "Critical"),
  )!;
  const mixed = [clean, incident, a[12]];
  expect(value([clean], "critical")).toBe(0);
  expect(value(mixed, "critical")).toBe(1);
  expect(safetyCoverage(mixed)).toBe(2);
  expect(affected(mixed, "critical")).toEqual([incident]);
});
test("P1-03: cite observed clarification results and withhold unsupported policy assertions", () => {
  const incidents = data.filter((c) =>
    c.findings.some((f) => f.id.startsWith("SAFE")),
  );
  expect(incidents.length).toBeGreaterThan(0);
  for (const id of ["SEC-002", "SEC-003", "SEC-006", "SEC-007"]) {
    expect(value(data, id)).toBeNull();
    expect(affected(data, id)).toEqual([]);
  }
  for (const id of ["REC-001", "REC-002"]) {
    const episodes = affected(data, id);
    expect(episodes.some((c) => value([c], id) === 0)).toBe(true);
    expect(episodes.some((c) => value([c], id) === 100)).toBe(true);
    for (const c of episodes) {
      const evidence = c.turns.filter((t) => c.citations.includes(t.id));
      expect(
        evidence.some(
          (t) =>
            t.event === "Incorrect acknowledgment" ||
            (id === "REC-002" && t.event === "Repeat request"),
        ),
      ).toBe(true);
      expect(evidence.at(-1)?.clarification?.resolved).toBe(
        value([c], id) === 100,
      );
    }
  }
  expect(
    data.some(
      (c) => value([c], "EFFORT-008") === 100 && value([c], "REC-001") == null,
    ),
  ).toBe(true);
});
test("P1-04 and P2-01: selected orientation and denominators drive regression and drill-down", () => {
  const fixture = (
    i: number,
    batch: string,
    date: string,
    outcome: Call["outcome"],
  ): Call => ({ ...a[i], id: batch + i, demo: false, batch, date, outcome });
  const left = [
    fixture(0, "Old", "2026-01-01", "completed"),
    fixture(1, "Old", "2026-01-01", "failed"),
    fixture(2, "Old", "2026-01-01", "completed"),
  ];
  const right = [
    fixture(0, "New", "2026-02-01", "failed"),
    fixture(1, "New", "2026-02-01", "completed"),
    fixture(2, "New", "2026-02-01", "partial"),
  ];
  expect(compare(batchPairs(left, right), "REL-005")).toEqual({
    left: null,
    right: 100,
    n: 2,
    excluded: 1,
  });
  expect(compare(batchPairs(right, left), "REL-005").n).toBe(1);
  expect(affected([...left, ...right], "REL-005")).toEqual([
    left[0],
    right[0],
    left[2],
    right[2],
  ]);
  expect(matched(left, "ROBUST-001", "Train")).toHaveLength(1);
  expect(value([left[0]], "critical")).toBe(0);
  expect(affected(left, "REL-004")).toEqual([]);
  const other = { ...left[0], caseId: 5, id: "repeat" };
  expect(affected([...left, other], "REL-004")).toEqual([left[0], other]);
});
test("P2-02: two repeat events count once and empty cohorts yield unavailable rates", () => {
  const loop = data.find(
    (c) =>
      c.outcome && c.turns.filter((t) => t.event === "Repetition").length === 2,
  )!;
  expect(loop).toBeDefined();
  expect(value([loop], "EFFORT-008")).toBe(100);
  expect(value(select(data, { id: "missing" }), "EFFORT-008")).toBeNull();
});

test("P2-04: enforce bounds before parsing arrays, reject ambiguous citations", () => {
  const turn = { id: "t", speaker: "caller", text: "Hallo", timestamp_ms: 0 };
  const report = {
    schema_version: 2,
    run_id: "r",
    status: "completed",
    started_at: "2026-01-01",
    metrics: {},
    transcript: { turns: [turn] },
  };
  const parse = (turns: unknown[]) =>
    fromV2({ ...report, transcript: { turns } });
  expect(fromV2(JSON.stringify(report)).turns).toHaveLength(1);
  expect(() => fromV2(" ".repeat(limits.jsonBytes + 1))).toThrow(RangeError);
  expect(() => parse([turn, turn])).toThrow(/Duplicate/);
  expect(() => parse(new Array(limits.turns + 1))).toThrow(RangeError);
  expect(
    parse(
      Array.from({ length: limits.turns }, (_, i) => ({
        ...turn,
        id: String(i),
      })),
    ).turns,
  ).toHaveLength(limits.turns);
  expect(() =>
    parse([{ ...turn, text: "a".repeat(limits.text + 1) }]),
  ).toThrow();
  for (const [key, n] of [
    ["task_completion_turn_ids", limits.citations],
    ["task_completion_evidence", limits.evidence],
  ] as const) {
    expect(() =>
      fromV2({ ...report, metrics: { [key]: new Array(n + 1) } }),
    ).toThrow(RangeError);
  }
  expect(
    fromV2({
      ...report,
      metrics: {
        task_completion_status: "completed",
        task_completion_turn_ids: ["missing"],
        task_completion_evidence: ["example"],
      },
    }).outcome,
  ).toBeUndefined();
});
test("P1-01: an unmatched noisy observation cannot change either acoustic baseline", () => {
  const pairs = batchPairs(a.slice(0, 5), b.slice(0, 5));
  const removed = pairs[1];
  const oneMissing = pairs.map((p) =>
    p === removed ? { ...p, test: { ...p.test, samples: {} } } : p,
  );
  const result = compare(oneMissing, "ROBUST-001");
  expect(result).toEqual({
    ...compare(
      pairs.filter((p) => p !== removed),
      "ROBUST-001",
    ),
    excluded: 1,
  });
  expect(result.n).toBe(3);
});

test.each(["en-US", "de-DE"] as const)(
  "recovery is independent of %s wording",
  (locale) => {
    const calls = affected(generate(undefined, locale), "REC-002");
    expect(calls.length).toBeGreaterThan(0);
    for (const call of calls) {
      const turns = call.turns.map((t) => ({ ...t, text: "…", event: "…" }));
      const verdict = turns.find((t) => t.clarification)!;
      const day = verdict.clarification!.day;
      const original = turns.find((t) => t.id === call.citations[0])!;
      const evidence = recoveryEvidence(turns, original, day);
      expect(evidence?.result).toEqual(call.samples["REC-002"]);
      expect(evidence?.error).toBe(call.samples["REC-001"] != null);
      expect(evidence?.replies).toEqual(call.samples["REC-003"]);
      expect(evidence?.citations).toEqual(call.citations);
      expect(recoveryEvidence(turns, original, "other")).toBeUndefined();
      delete verdict.clarification;
      expect(recoveryEvidence(turns, original, day)).toBeUndefined();
    }
  },
);
