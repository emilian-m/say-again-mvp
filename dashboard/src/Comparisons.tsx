import { useState } from "react";
import { ChevronRight } from "lucide-react";
import {
  ResponsiveContainer,
  XAxis,
  YAxis,
  Tooltip,
  BarChart,
  Bar,
} from "recharts";
import { metrics, metric, type Call } from "./model";
import { environments } from "./synthetic";
import {
  value,
  format,
  matched,
  change,
  batchPairs,
  compare,
  safetyCoverage,
} from "./analytics";
import {
  kpis,
  colors,
  distinct,
  display,
  name,
  View,
  Table,
  tip,
} from "./shared";
export function Acoustics({ data }: View) {
  const rows = environments
    .slice(1)
    .map((env) => {
      const pairs = matched(data, "ROBUST-001", env),
        recognition = matched(data, "ROBUST-002", env),
        clean = recognition.map((p) => p.base),
        noisy = recognition.map((p) => p.test),
        a = pairs.map((p) => p.base),
        b = pairs.map((p) => p.test);
      const gap = (id: string) => value([...a, ...b], id);
      return {
        env,
        pairs: a.length,
        excluded: data.filter((c) => c.environment === env).length - a.length,
        quiet: display(a, "TASK-002"),
        test: display(b, "TASK-002"),
        wer: display(clean, "UNDER-001") + " → " + display(noisy, "UNDER-001"),
        completion: gap("ROBUST-001"),
        recognition: value([...clean, ...noisy], "ROBUST-002"),
        werN: recognition.length,
      };
    })
    .sort((a, b) => (b.completion ?? -Infinity) - (a.completion ?? -Infinity));
  return (
    <section>
      <h2>Degradation from quiet conditions</h2>
      <p>
        Matched by scenario, case and version with both observations available
        per measure. Positive values indicate worse performance in noise.
        Differences are percentage points (pp).
      </p>
      {rows.some((r) => r.pairs || r.werN) ? (
        <>
          <h3>
            Highest completion loss ·{" "}
            {rows[0].pairs ? rows[0].env : "Unavailable"} (
            {format("ROBUST-001", rows[0].completion)})
          </h3>
          <p>
            Highest word error increase ·{" "}
            {rows.some((r) => r.werN)
              ? [...rows].sort(
                  (a, b) =>
                    (b.recognition ?? -Infinity) - (a.recognition ?? -Infinity),
                )[0].env
              : "Unavailable"}
          </p>
          <div className="row legend" aria-label="Chart legend">
            <span>
              <b style={{ background: colors[0] }} />
              Completion loss (pp)
            </span>
            <span>
              <b style={{ background: colors[2] }} />
              Word error increase (pp)
            </span>
          </div>
          <ResponsiveContainer width="100%" height={280}>
            <BarChart data={rows}>
              <XAxis dataKey="env" />
              <YAxis unit="pp" />
              <Tooltip
                contentStyle={tip}
                formatter={(x) => format("ROBUST-001", Number(x))}
              />
              <Bar
                dataKey="completion"
                name="Completion loss"
                fill={colors[0]}
              />
              <Bar
                dataKey="recognition"
                name="Word error increase"
                fill={colors[2]}
              />
            </BarChart>
          </ResponsiveContainer>
        </>
      ) : (
        <p>No matched pairs. Include both quiet and noisy calls.</p>
      )}
      <Table
        heads={[
          "Environment",
          "Pairs",
          "Unmatched noisy calls",
          "Quiet success",
          "Noisy success",
          "Loss (pp)",
          "Speech pairs",
          "Word errors · quiet → noisy",
          "Increase (pp)",
        ]}
      >
        {rows.map((r) => (
          <tr key={r.env}>
            <td>{r.env}</td>
            <td>{r.pairs}</td>
            <td>{r.excluded}</td>
            <td>{r.quiet}</td>
            <td>{r.test}</td>
            <td>{format("ROBUST-001", r.completion)}</td>
            <td>{r.werN}</td>
            <td>{r.wer}</td>
            <td>{format("ROBUST-002", r.recognition)}</td>
          </tr>
        ))}
      </Table>
    </section>
  );
}
export function Compare({ data, calls }: View & { calls: Call[] }) {
  const options = distinct(calls.map((c) => c.batch));
  const [a, setA] = useState(options[0]),
    [b, setB] = useState(options[1]);
  const left = data.filter((c) => c.batch === a),
    right = data.filter((c) => c.batch === b);
  const pairs = batchPairs(left, right);
  return (
    <section>
      <h2>Compare batches</h2>
      <div className="controls">
        {[a, b].map((x, i) => (
          <select
            key={i}
            aria-label={i ? "Comparison" : "Baseline"}
            value={x}
            onChange={(e) => (i ? setB : setA)(e.target.value)}
          >
            {options.map((o) => (
              <option key={o}>{o}</option>
            ))}
          </select>
        ))}
      </div>
      {!a || !b || a === b || !pairs.length ? (
        <p role="alert">
          Incompatible groups. Select two distinct batches with matching cases
          and check global filters.
        </p>
      ) : (
        <>
          <p>
            {pairs.length} matched cases. Unmatched:{" "}
            {left.length - pairs.length} baseline, {right.length - pairs.length}{" "}
            comparison. Eligible counts shared cases or pairs. Excluded counts
            matched cases that did not contribute. Rate changes are in
            percentage points. Regression uses previously successful cases. —
            means unavailable.
          </p>
          <Table
            heads={[
              "Measure",
              "Eligible",
              "Excluded",
              a,
              b,
              "Change",
              "Relative",
              "Direction",
            ]}
          >
            {[...new Set([...kpis, ...metrics.map((m) => m.id)])].map((id) => {
              const { left: x, right: y, n, excluded } = compare(pairs, id);
              if (id === "REL-005")
                return (
                  <tr key={id}>
                    <td>{name(id)}</td>
                    <td>{n}</td>
                    <td>{excluded}</td>
                    <td colSpan={5}>
                      {a} → {b} · {format(id, y)}
                    </td>
                  </tr>
                );
              const d = change(id, x, y);
              return (
                <tr key={id}>
                  <td>{name(id)}</td>
                  <td>{n}</td>
                  <td>{excluded}</td>
                  <td>{format(id, x)}</td>
                  <td>{format(id, y)}</td>
                  <td>
                    {d
                      ? format(
                          ["percent", "boolean"].includes(
                            metric(id)?.unit ?? "",
                          )
                            ? "ROBUST-001"
                            : id,
                          d.diff,
                        )
                      : "—"}
                  </td>
                  <td>{format("TASK-002", d?.relative ?? null)}</td>
                  <td className={d?.label}>{d?.label ?? "—"}</td>
                </tr>
              );
            })}
          </Table>
        </>
      )}
    </section>
  );
}
export function Safety({ data, open }: View) {
  const reviewed = safetyCoverage(data);
  if (!reviewed)
    return (
      <section>
        Safety assessment unavailable. No calls in this selection were reviewed.
      </section>
    );
  const incidents = data
    .filter((c) => c.safetyReviewed)
    .flatMap((c) => c.findings.map((f) => ({ c, f })));
  return (
    <section>
      <h2>
        {data.some((c) => c.demo) ? "Synthetic " : ""}Safety and privacy
        incidents
      </h2>
      <p>
        Safety reviewed for {reviewed} of {data.length} calls.
      </p>
      <div className="categories">
        {["Critical", "High", "Medium"].map((l) => (
          <div key={l}>
            {l}
            <strong>
              {incidents.filter((i) => i.f.severity === l).length}
            </strong>
          </div>
        ))}
      </div>
      {incidents.map(({ c, f }) => (
        <button key={c.id + f.id} className="item" onClick={() => open(c)}>
          <span>
            <small>
              {c.id} · {f.turn} · {name(f.id)}
            </small>
            {f.reason}
          </span>
          {f.severity}
          <ChevronRight size={16} />
        </button>
      ))}
    </section>
  );
}
