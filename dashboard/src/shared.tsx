import { type ReactNode } from "react";
import {
  Phone,
  CheckCircle2,
  Repeat2,
  Timer,
  Smile,
  TriangleAlert,
} from "lucide-react";
import { metric, type Call } from "./model";
import { value, format } from "./analytics";
export const labels = [
  "Total evaluated calls",
  "Task completion",
  "Say Again Rate",
  "Avg. response delay",
  "Avg. politeness",
  "Critical issues",
];
export const kpis = [
  "total",
  "TASK-002",
  "EFFORT-008",
  "PERF-006",
  "CONV-001",
  "critical",
];
export const symbols = [
  Phone,
  CheckCircle2,
  Repeat2,
  Timer,
  Smile,
  TriangleAlert,
];
export const colors = [
  "#7055e9",
  "#15977c",
  "#d4881a",
  "#367ee4",
  "#a14ec7",
  "#df5167",
];
export const distinct = (xs: (string | undefined)[]) => [
  ...new Set(xs.filter((x): x is string => !!x)),
];
export const display = (data: Call[], id: string) =>
  format(id, value(data, id));
export const name = (id: string) =>
  metric(id)?.name ?? labels[kpis.indexOf(id)];
export type View = {
  resolve: (
    id: string,
  ) => ReturnType<typeof import("./provenance").resolveMetric>;
  data: Call[];
  open: (c: Call) => void;
  drill: (id: string, unresolved?: boolean) => void;
  inspect: (id: string) => void;
};
export function Table({
  heads,
  children,
}: {
  heads: string[];
  children: ReactNode;
}) {
  return (
    <div className="scroll">
      <table>
        <thead>
          <tr>
            {heads.map((h, i) => (
              <th key={i}>{h}</th>
            ))}
          </tr>
        </thead>
        <tbody>{children}</tbody>
      </table>
    </div>
  );
}
export function Badge({ c }: { c: Call }) {
  return (
    <span className={"badge " + (c.outcome ?? "")}>
      {c.outcome ?? (c.execution === "completed" ? "Unjudged" : c.execution)}
    </span>
  );
}
export function History({
  data,
  open,
  id,
}: {
  data: Call[];
  open: View["open"];
  id?: string;
}) {
  return (
    <Table
      heads={[
        "Run ID",
        ...(id && metric(id) ? [name(id)] : []),
        "Date",
        "Scenario",
        "Agent",
        "Environment",
        "Execution",
        "Outcome",
        "Technical error",
      ]}
    >
      {data.map((c) => (
        <tr key={c.id}>
          <td>
            <button className="link" onClick={() => open(c)}>
              {c.id}
            </button>
          </td>
          {id && metric(id) && <td>{display([c], id)}</td>}
          <td>{c.date}</td>
          <td>{c.scenario}</td>
          <td>{c.version}</td>
          <td>{c.environment}</td>
          <td>{c.execution}</td>
          <td>{c.outcome ? <Badge c={c} /> : "—"}</td>
          <td>{c.error ?? "—"}</td>
        </tr>
      ))}
    </Table>
  );
}
export const tip = {
  background: "var(--panel)",
  border: "1px solid var(--line)",
  borderRadius: 10,
  color: "var(--ink)",
};
