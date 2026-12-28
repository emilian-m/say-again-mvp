import { useState } from "react";
import { ArrowRight, ChevronRight } from "lucide-react";
import { groups, metrics, metric, type Call } from "./model";
import { value, format, points } from "./analytics";
import { display, name, View, Badge } from "./shared";
export function Explorer({ resolve, inspect }: View) {
  const [q, setQ] = useState(""),
    [group, setGroup] = useState(""),
    [status, setStatus] = useState("");
  const rows = metrics.filter(
    (m) =>
      m.id.startsWith(group) &&
      m.status.includes(status) &&
      [m.id, m.name, m.customer_question]
        .join(" ")
        .toLowerCase()
        .includes(q.toLowerCase()),
  );
  return (
    <>
      <div className="controls">
        <input
          aria-label="Search metrics"
          placeholder="Search metrics or IDs"
          value={q}
          onChange={(e) => setQ(e.target.value)}
        />
        <select
          aria-label="Category"
          onChange={(e) => setGroup(e.target.value)}
        >
          <option value="">All categories</option>
          {groups.map((g) => (
            <option key={g.category} value={g.category}>
              {g.title}
            </option>
          ))}
        </select>
        <select aria-label="Status" onChange={(e) => setStatus(e.target.value)}>
          <option value="">All statuses</option>
          <option>planned</option>
          <option>experimental</option>
        </select>
        {rows.length} metrics
      </div>
      {groups.map((g) => {
        const list = rows.filter((m) => m.id.startsWith(g.category));
        return list.length ? (
          <section key={g.category}>
            <h2>{g.title}</h2>
            {list.map((m) => (
              <button className="item" key={m.id} onClick={() => inspect(m.id)}>
                <span>
                  <small>
                    {m.id} · {m.status}
                  </small>
                  {m.name}
                  <small>{m.customer_question}</small>
                </span>
                <b>
                  {display(resolve(m.id).calls, m.id)}
                  <small>{resolve(m.id).source}</small>
                </b>
                <ChevronRight size={16} />
              </button>
            ))}
          </section>
        ) : null;
      })}
    </>
  );
}
export function MetricDetail({
  data,
  id,
  drill,
}: {
  data: Call[];
  id: string;
  drill: View["drill"];
}) {
  const m = metric(id)!,
    xs = points(data, id).sort((a, b) => a - b);
  const fractions = data.flatMap((c) => {
    const x = c.samples[id];
    return Array.isArray(x) ? [x] : [];
  });
  return (
    <>
      <small>
        {id} · {m.status} · v{m.version} ·{" "}
        {value(data, id) == null
          ? "Unavailable"
          : data[0].demo
            ? "Simulated"
            : "Measured"}
        {id === "PERF-001" && " · Simulation time"}
      </small>
      <h2>
        {m.name} · {display(data, id)}
      </h2>
      <p>{m.customer_question}</p>
      <h3>Measurement method</h3>
      {m.calculation}
      <p>
        Unit: {m.unit} · Direction: {m.direction}
        {m.unit === "boolean" ? " · Shown as % true" : ""}
      </p>
      {fractions.length > 0 && (
        <p>
          {fractions.reduce((n, x) => n + x[0], 0)} /{" "}
          {fractions.reduce((n, x) => n + x[1], 0)} ·{" "}
          {data.length - fractions.length} excluded calls
        </p>
      )}
      {xs.length > 0 && (
        <p>
          {xs.length} samples ·{" "}
          {m.unit === "ms"
            ? "Median " +
              format(
                id,
                (xs[Math.floor((xs.length - 1) / 2)] +
                  xs[Math.floor(xs.length / 2)]) /
                  2,
              ) +
              " · p95 " +
              format(id, xs[Math.ceil(xs.length * 0.95) - 1])
            : m.unit === "score_1_5"
              ? [1, 2, 3, 4, 5]
                  .map((x) => x + "★ × " + xs.filter((a) => a === x).length)
                  .join(" · ")
              : ""}
        </p>
      )}
      {value(data, id) == null && (
        <p>
          Unavailable for this selection.{" "}
          {data.length &&
          data.every((c) => c.demo) &&
          ["SEC-002", "SEC-003", "SEC-006", "SEC-007"].includes(id)
            ? "The demo contains no verification logs, field permission policy, consent records or controlled challenges."
            : "Check evidence, complete outcomes and matched baselines."}
        </p>
      )}
      <p>
        {id === "ROBUST-003"
          ? "Standard speech compared with regional accent."
          : id === "ROBUST-004"
            ? "Standard pace compared with fast speech."
            : id === "ROBUST-005"
              ? "Loss-free audio compared with packet loss."
              : id === "REL-006"
                ? "Evidence coverage for task verdicts (TASK-001)."
                : id === "VOICE-002"
                  ? "Agent speech only."
                  : id === "PERF-007"
                    ? "Illustrative gap rule: over 1,500 ms."
                    : id === "PERF-004"
                      ? "Includes recognition, response generation and synthesis."
                      : id === "COST-002"
                        ? "Select execution Completed for a fully judged cohort."
                        : ""}
      </p>
      <h3>Required evidence</h3>
      {m.requires.join(", ") || "See dependencies and measurement method."}
      <p>Dependencies: {m.depends_on.join(", ") || "None"}</p>
      <button
        className="primary"
        disabled={value(data, id) == null}
        onClick={() => drill(id)}
      >
        Explore calls <ArrowRight size={15} />
      </button>
    </>
  );
}
export function Transcript({ c, id }: { c: Call; id?: string }) {
  return (
    <>
      <h2>
        {c.id} · {c.scenario}
      </h2>
      <p>
        {c.date} · {c.batch} · {c.version} · {c.environment} · {c.variant}
      </p>
      <Badge c={c} /> {c.error}
      {c.botTurns != null && (
        <p>
          Reported bot turns {c.botTurns} · Verified exchanges{" "}
          {display([c], "EFFORT-009")}
        </p>
      )}
      <h3>Judge evidence</h3>
      {c.judge} {c.citations.join(" · ")}
      {c.demo && <small>Simulated judge · Demo rubric v1</small>}
      {c.findings.map((f) => (
        <p key={f.id}>
          {f.severity} · {f.id} · {f.turn} — {f.reason}
        </p>
      ))}
      <p>
        {id && metric(id) && value([c], id) != null
          ? name(id) + " " + display([c], id) + " · "
          : ""}
        Response delay {display([c], "PERF-006")} · Politeness{" "}
        {display([c], "CONV-001")}
      </p>
      <h3>Transcript</h3>
      {!c.turns.some((t) => t.audio) && (
        <p>
          {!c.demo && document.getElementById("replay")
            ? "Use Back to replay for available audio."
            : "Recording unavailable"}
        </p>
      )}
      {c.turns.map((t) => {
        const [before, after] = t.phrase ? t.text.split(t.phrase) : [t.text];
        return (
          <article key={t.id} className={t.speaker}>
            <small>
              {t.speaker === "bot" ? "Agent" : "Caller"} · {t.id} ·{" "}
              {(t.timestamp_ms / 1000).toFixed(2)}s{" "}
              {t.end ? "– " + (t.end / 1000).toFixed(2) + "s" : ""}
            </small>
            {t.event && (
              <mark>
                {t.event} {t.source && "↩ " + t.source}
              </mark>
            )}
            <div lang={c.locale}>
              {before}
              {t.phrase && <mark>{t.phrase}</mark>}
              {after}
            </div>
            {t.heard && (
              <small>
                Heard: <span lang={c.locale}>{t.heard}</span>
              </small>
            )}
            {t.audio && <audio controls src={t.audio} />}
          </article>
        );
      })}
    </>
  );
}
