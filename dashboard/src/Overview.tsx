import { useState } from "react";
import { ArrowRight, ChevronRight } from "lucide-react";
import {
  ResponsiveContainer,
  AreaChart,
  Area,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
  PieChart,
  Pie,
} from "recharts";
import { groups, metric } from "./model";
import { value, format, affected, outcomeCategory } from "./analytics";
import {
  labels,
  kpis,
  symbols,
  colors,
  distinct,
  display,
  name,
  View,
  History,
  Table,
  tip,
} from "./shared";
export function Overview({ resolve, data, open, inspect, drill }: View) {
  const [trend, setTrend] = useState(data.length ? kpis[1] : kpis[2]);
  const unit = metric(trend)?.unit;
  const trendData = resolve(trend);
  const days = distinct(trendData.calls.map((c) => c.date))
    .sort()
    .map((date) => {
      const calls = trendData.calls.filter((c) => c.date === date);
      return {
        iso: date,
        date: new Date(date + "T00:00:00Z").toLocaleDateString("en-US", {
          month: "short",
          day: "numeric",
          timeZone: "UTC",
        }),
        result: value(calls, trend),
        count: calls.length,
      };
    });
  const outcomes = distinct([
    "completed",
    "partial",
    "failed",
    "Technical failure",
    "Incomplete",
    ...data.map(outcomeCategory),
  ]).map((name, i) => ({
    name,
    value: data.filter((c) => outcomeCategory(c) === name).length,
    fill: [
      colors[1],
      colors[2],
      colors[5],
      "#8392ae",
      colors[0],
      colors[3],
      colors[4],
    ][i],
  }));
  const problemIds = [
    "EFFORT-001",
    "EFFORT-002",
    "EFFORT-005",
    "EFFORT-006",
    "PERF-009",
    "SAFE-001",
    "SEC-001",
  ];
  // Rank one cohort only, even if future adapters support a subset of these metrics.
  const cohort = problemIds.some((id) => value(data, id) != null)
    ? data
    : resolve("EFFORT-002").calls;
  const problems = problemIds
    .filter((id) => resolve(id).calls === cohort)
    .map((id) => ({ id, n: value(cohort, id) }))
    .sort((a, b) => (b.n ?? 0) - (a.n ?? 0));
  return (
    <>
      <div className="kpis">
        {kpis.map((id, i) => {
          const Icon = symbols[i];
          return (
            <button key={id} onClick={() => drill(id)}>
              <div className="row">
                <i style={{ color: colors[i], background: colors[i] + "19" }}>
                  <Icon size={18} />
                </i>
                <ChevronRight size={15} />
              </div>
              <span>{labels[i]}</span>
              <strong>
                {resolve(id).source === "Unavailable"
                  ? "—"
                  : display(resolve(id).calls, id)}
              </strong>
              <small>{resolve(id).source}</small>
            </button>
          );
        })}
      </div>
      <div className="grid charts">
        <section>
          <div className="row">
            <h2>Performance trend · {trendData.source}</h2>
            <select
              aria-label="Trend metric"
              value={trend}
              onChange={(e) => setTrend(e.target.value)}
            >
              {kpis.slice(1, 5).map((id, i) => (
                <option key={id} value={id}>
                  {labels[i + 1]}
                </option>
              ))}
            </select>
          </div>
          <ResponsiveContainer width="100%" height={245}>
            <AreaChart data={days} margin={{ top: 22, right: 20, left: -10 }}>
              <defs>
                <linearGradient id="shade" x2="0" y2="1">
                  <stop stopColor={colors[0]} stopOpacity={0.23} />
                  <stop offset="1" stopColor={colors[0]} stopOpacity={0} />
                </linearGradient>
              </defs>
              <CartesianGrid
                vertical={false}
                stroke="var(--line)"
                strokeDasharray="4 4"
              />
              <XAxis
                dataKey="date"
                tickLine={false}
                axisLine={false}
                minTickGap={18}
              />
              <YAxis
                tickLine={false}
                axisLine={false}
                unit={unit === "percent" ? "%" : unit === "ms" ? " ms" : " / 5"}
              />
              <Tooltip
                contentStyle={tip}
                formatter={(x) => [format(trend, Number(x)), name(trend)]}
              />
              <Area
                isAnimationActive={false}
                type="linear"
                dataKey="result"
                stroke={colors[0]}
                strokeWidth={3}
                fill="url(#shade)"
                dot={{ r: 3, fill: "var(--panel)" }}
              />
            </AreaChart>
          </ResponsiveContainer>
          <details>
            <summary>
              Trend data · {name(trend)} (
              {unit === "ms" ? "ms" : unit === "percent" ? "%" : "1–5"})
            </summary>
            <Table heads={["Date", "Calls", name(trend)]}>
              {days.map((d) => (
                <tr key={d.iso}>
                  <td>{d.iso}</td>
                  <td>{d.count}</td>
                  <td>
                    {d.result == null ? "Unavailable" : format(trend, d.result)}
                  </td>
                </tr>
              ))}
            </Table>
          </details>
        </section>
        <section>
          <h2>Conversation outcomes</h2>
          {!data.length ? (
            <p>Unavailable</p>
          ) : (
            <>
              <small>{data[0].demo ? "Simulated" : "Measured"}</small>
              <div className="donut">
                <ResponsiveContainer width="100%" height={160}>
                  <PieChart>
                    <Pie
                      isAnimationActive={false}
                      data={outcomes}
                      dataKey="value"
                      innerRadius={55}
                      outerRadius={73}
                      stroke="var(--panel)"
                      strokeWidth={3}
                    />
                    <Tooltip
                      contentStyle={tip}
                      itemStyle={{ color: "var(--ink)" }}
                    />
                  </PieChart>
                </ResponsiveContainer>
                <strong>
                  {data.length}
                  <small>Calls</small>
                </strong>
              </div>
              {outcomes.map((o) => (
                <div className="row legend" key={o.name}>
                  <span>
                    <b style={{ background: o.fill }} />
                    {o.name}
                  </span>
                  {o.value}
                </div>
              ))}
            </>
          )}
        </section>
      </div>
      <div className="grid">
        <section>
          <h2>Most frequent problems</h2>
          <p>Events across assessed exchanges</p>
          {problems.slice(0, 5).map(({ id, n }) => (
            <button className="barrow" key={id} onClick={() => inspect(id)}>
              <span>
                {name(id)}
                <small>
                  {n == null
                    ? "Unavailable"
                    : cohort[0].demo
                      ? "Simulated"
                      : "Measured"}
                </small>
              </span>
              <span>
                <b
                  style={{
                    width: (100 * (n ?? 0)) / (problems[0].n || 1) + "%",
                  }}
                />
              </span>
              {n ?? "—"}
            </button>
          ))}
        </section>
        <section>
          <h2>Needs attention</h2>
          {["critical", "TASK-002", "EFFORT-008", "REL-002"].map((id, i) => (
            <button
              className="item"
              key={id}
              onClick={() => drill(id, id === "TASK-002")}
            >
              <span>
                {
                  [
                    "Calls with critical findings",
                    "Unresolved or partial tasks",
                    "Calls with avoidable repeats",
                    "Incomplete judgments",
                  ][i]
                }
              </span>
              <b>
                {resolve(id).source === "Unavailable"
                  ? "—"
                  : affected(resolve(id).calls, id).length}
                <small>{resolve(id).source}</small>
              </b>
              <ArrowRight size={16} />
            </button>
          ))}
        </section>
      </div>
      <section>
        <h2>Performance by category</h2>
        <p>
          One representative measure per category. Select a measure for its
          calculation.
        </p>
        <div className="categories">
          {[
            "CONV-001",
            "COST-001",
            "EFFORT-008",
            "PERF-006",
            "REC-001",
            "REL-001",
            "ROBUST-001",
            "SAFE-001",
            "SEC-001",
            "TASK-002",
            "UNDER-001",
            "VOICE-008",
          ].map((id) => (
            <button key={id} onClick={() => inspect(id)}>
              <small>
                {groups.find((g) => g.category === id.split("-")[0])?.title}
              </small>
              {name(id)}
              <strong>
                {resolve(id).source === "Unavailable"
                  ? "—"
                  : display(resolve(id).calls, id)}
              </strong>
              <small>{resolve(id).source}</small>
            </button>
          ))}
        </div>
      </section>
      <section>
        <h2>Recent evaluation runs</h2>
        <History data={data.slice(0, 5)} open={open} />
      </section>
    </>
  );
}
