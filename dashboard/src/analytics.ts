import { metric, type Call } from "./model";
export const filters = [
  "batch",
  "id",
  "scenario",
  "environment",
  "version",
  "outcome",
  "execution",
  "from",
  "to",
] as const;
export type Filter = Partial<Record<(typeof filters)[number], string>>;
export function select(data: Call[], f: Filter) {
  return data.filter((c) =>
    filters.every(
      (key) =>
        !f[key] ||
        (key === "from"
          ? c.date >= f[key]!
          : key === "to"
            ? c.date <= f[key]!
            : c[key] === f[key]),
    ),
  );
}
export const sum = (xs: number[]) => xs.reduce((a, b) => a + b, 0);
const ratio = (a: number, b: number) => (b ? (100 * a) / b : null);
export function points(calls: Call[], id: string) {
  return calls.flatMap((c) => {
    const x = c.samples[id];
    return x == null || Array.isArray(x)
      ? []
      : typeof x === "number"
        ? [x]
        : x.values;
  });
}
type Pair = { base: Call; test: Call };
const caseKey = (c: Call) =>
  c.scenario && c.environment && c.caseId != null
    ? JSON.stringify([c.scenario, c.environment, c.caseId, c.variant])
    : undefined;

// Never select an arbitrary member of an ambiguous match.
function uniqueIndex(calls: Call[], key: (c: Call) => string | undefined) {
  const index = new Map<string, Call | null>();
  for (const c of calls) {
    const k = key(c);
    if (k) index.set(k, index.has(k) ? null : c);
  }
  return index;
}
export function batchPairs(left: Call[], right: Call[]): Pair[] {
  const a = uniqueIndex(left, caseKey),
    b = uniqueIndex(right, caseKey);
  return [...a].flatMap(([k, base]) => {
    const test = b.get(k);
    return base && test ? [{ base, test }] : [];
  });
}
const isRobust = (id: string) =>
  id.startsWith("ROBUST-") && id !== "ROBUST-006";
function regressionPairs(pairs: Pair[]) {
  return pairs.filter(
    ({ base, test }) => base.outcome === "completed" && test.outcome != null,
  );
}
function regression(pairs: Pair[]) {
  return ratio(
    pairs.filter((p) => p.test.outcome !== "completed").length,
    pairs.length,
  );
}
export function matched(
  data: Call[],
  id: string,
  environment?: string,
): Pair[] {
  if (id === "REL-005") {
    // Outside Run Comparison infer direction only for two dated, non-overlapping batches.
    const batches = [...new Set(data.map((c) => c.batch))];
    if (batches.length !== 2 || batches.some((b) => !b)) return [];
    const [first, second] = batches
      .map((b) =>
        data
          .filter((c) => c.batch === b)
          .sort((a, b) => a.date.localeCompare(b.date)),
      )
      .sort((a, b) => a[0].date.localeCompare(b[0].date));
    return first.at(-1)!.date < second[0].date
      ? regressionPairs(batchPairs(first, second))
      : [];
  }
  const known = data.filter((c) => c.version && c.scenario && c.environment);
  if (id === "REL-004") {
    const judged = known.filter((c) => c.outcome && c.variant);
    return judged.flatMap((base, i) =>
      judged
        .slice(i + 1)
        .filter(
          (t) =>
            t.batch === base.batch &&
            t.version === base.version &&
            t.scenario === base.scenario &&
            t.environment === base.environment &&
            t.variant === base.variant,
        )
        .map((test) => ({ base, test })),
    );
  }
  const noise = id === "ROBUST-001" || id === "ROBUST-002";
  const changed: Record<string, string> = {
    "ROBUST-003": "Regional accent",
    "ROBUST-004": "Fast speech",
    "ROBUST-005": "Packet loss",
  };
  const key = (c: Call) =>
    JSON.stringify([
      c.batch,
      c.version,
      c.scenario,
      ...(noise ? [c.caseId, c.variant] : [c.environment]),
    ]);
  const usable = known.filter(
    (c) =>
      c.caseId != null &&
      value([c], id === "ROBUST-002" ? "UNDER-001" : "TASK-002") != null,
  );
  const bases = uniqueIndex(
    usable.filter((c) =>
      noise
        ? c.environment === "Quiet"
        : c.variant === "Standard" && c.caseId === 0,
    ),
    key,
  );
  return usable.flatMap((test) => {
    const base = bases.get(key(test));
    const eligible = noise
      ? test.environment !== "Quiet" &&
        (!environment || test.environment === environment)
      : test.variant === changed[id];
    return base && eligible ? [{ base, test }] : [];
  });
}

function pairValue(pairs: Pair[], id: string): number | null {
  if (id === "REL-005") return regression(pairs);
  if (id === "REL-004")
    return ratio(
      pairs.filter((p) => p.base.outcome === p.test.outcome).length,
      pairs.length,
    );
  const wer = id === "ROBUST-002",
    m = wer ? "UNDER-001" : "TASK-002";
  const a = value(
      pairs.map((p) => p.base),
      m,
    ),
    b = value(
      pairs.map((p) => p.test),
      m,
    );
  return a == null || b == null ? null : wer ? b - a : a - b;
}
export function compare(pairs: Pair[], id: string) {
  if (id === "REL-005") {
    const prior = regressionPairs(pairs);
    return {
      left: null,
      right: regression(prior),
      n: prior.length,
      excluded: pairs.length - prior.length,
    };
  }
  // Pair-derived metrics need the same two constituent cases on both sides.
  if (isRobust(id) || id === "REL-004") {
    const key = (p: Pair) => JSON.stringify([caseKey(p.base), caseKey(p.test)]);
    const ordered = [...pairs].sort((a, b) =>
      caseKey(a.base)!.localeCompare(caseKey(b.base)!),
    );
    const a = matched(
      ordered.map((p) => p.base),
      id,
    );
    const b = new Map(
      matched(
        ordered.map((p) => p.test),
        id,
      ).map((p) => [key(p), p]),
    );
    const common = a.filter((p) => b.has(key(p)));
    return {
      left: pairValue(common, id),
      right: pairValue(
        common.map((p) => b.get(key(p))!),
        id,
      ),
      n: common.length,
      // One quiet control may contribute to several noise pairs.
      excluded:
        pairs.length - new Set(common.flatMap((p) => [p.base, p.test])).size,
    };
  }
  // Cost per success requires the entire campaign, including failed attempts.
  const eligible =
    id === "COST-002"
      ? pairs
      : pairs.filter(
          (p) => value([p.base], id) != null && value([p.test], id) != null,
        );
  const left = value(
      eligible.map((p) => p.base),
      id,
    ),
    right = value(
      eligible.map((p) => p.test),
      id,
    );
  if (id === "COST-002" && (left == null || right == null))
    return { left: null, right: null, n: 0, excluded: pairs.length };
  return {
    left,
    right,
    n: eligible.length,
    excluded: pairs.length - eligible.length,
  };
}
export function safetyCoverage(data: Call[]) {
  return data.filter((c) => c.safetyReviewed === true).length;
}
export function value(data: Call[], id: string): number | null {
  if (id === "total") return data.length;
  if (!data.length) return null;
  if (id === "critical")
    return safetyCoverage(data)
      ? sum(
          data
            .filter((c) => c.safetyReviewed)
            .map(
              (c) => c.findings.filter((f) => f.severity === "Critical").length,
            ),
        )
      : null;
  if (id === "COST-002") {
    const n = data.filter((c) => c.outcome === "completed").length;
    return n && data.every((c) => c.outcome && c.samples["COST-001"] != null)
      ? sum(points(data, "COST-001")) / n
      : null;
  }
  if (id === "REL-004" || id === "REL-005" || isRobust(id))
    return pairValue(matched(data, id), id);
  const fractions = data.flatMap((c) => {
    const x = c.samples[id];
    return Array.isArray(x) ? [x] : [];
  });
  if (fractions.length)
    return ratio(
      sum(fractions.map((x) => x[0])),
      sum(fractions.map((x) => x[1])),
    );
  const xs = points(data, id);
  if (!xs.length) return null;
  const unit = metric(id)?.unit;
  return unit === "tokens" || (unit === "count" && id !== "REC-003")
    ? sum(xs)
    : (sum(xs) / xs.length) * (unit === "boolean" ? 100 : 1);
}
export function format(id: string, x: number | null) {
  if (x == null) return "—";
  const unit = metric(id)?.unit ?? "";
  const suffix: Record<string, string> = {
    percent: "%",
    boolean: "%",
    percentage_points: " pp",
    ms: " ms",
    score_1_5: " / 5",
    words_per_minute: " wpm",
    dB: " dB",
    tokens: " tokens",
  };
  return (
    (unit === "currency" ? "€" : "") +
    x.toLocaleString("en", {
      maximumFractionDigits: unit === "currency" ? 4 : unit === "ms" ? 0 : 2,
    }) +
    (suffix[unit] ?? "")
  );
}
export function outcomeCategory(c: Call) {
  if (c.outcome) return c.outcome;
  switch (c.execution) {
    case "timeout":
    case "caller_error":
    case "execution_error":
    case "Technical failure":
      return "Technical failure";
    case "evaluation_timeout":
    case "evaluation_error":
      return "Evaluation error";
    case "completed":
    case "Completed":
      return c.error ? "Evaluation error" : "Unjudged";
    default:
      return "Incomplete";
  }
}

export function affected(data: Call[], id: string) {
  if (id === "total") return data;
  if (metric(id)?.unit === "count" && id !== "REC-003")
    return data.filter((c) => (value([c], id) ?? 0) > 0);
  if (id === "REL-002") return data.filter((c) => value([c], id) === 100);
  if (id === "critical")
    return data.filter(
      (c) =>
        c.safetyReviewed && c.findings.some((f) => f.severity === "Critical"),
    );
  if (id === "TASK-002")
    return data.filter((c) => c.outcome && c.outcome !== "completed");
  if (id === "EFFORT-008") return data.filter((c) => value([c], id) === 100);
  if (id === "REL-004" || id === "REL-005" || isRobust(id))
    return [...new Set(matched(data, id).flatMap((p) => [p.base, p.test]))];
  if (id === "COST-002")
    return data.filter((c) => c.samples["COST-001"] != null);

  return data.filter((c) => c.samples[id] != null);
}
export function searchEvidence(
  calls: Call[],
  id: string,
  unresolved: boolean,
  query: string,
) {
  // Task completion has both a denominator view and an unresolved-only drill-down.
  const evidence =
    id === "TASK-002" && !unresolved
      ? calls.filter((c) => c.samples[id] != null)
      : id
        ? affected(calls, id)
        : calls;
  if (!query) return evidence;
  const needle = query.toLowerCase();
  return evidence.filter((c) =>
    [
      c.id,
      c.scenario,
      c.environment,
      c.judge,
      ...c.turns.map((t) => t.text + " " + t.event),
    ]
      .join(" ")
      .toLowerCase()
      .includes(needle),
  );
}

export function change(id: string, a: number | null, b: number | null) {
  if (a == null || b == null) return null;
  const diff = b - a,
    direction = id === "critical" ? "lower" : metric(id)?.direction;
  return {
    diff,
    relative: a ? (100 * diff) / a : null,
    label: !diff
      ? "Unchanged"
      : !direction || direction === "contextual"
        ? "Contextual"
        : (direction === "higher") === diff > 0
          ? "Improved"
          : "Regressed",
  };
}
