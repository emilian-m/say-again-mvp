import { useState, useEffect, useRef, type ReactNode } from "react";
import { createRoot } from "react-dom/client";
import {
  HashRouter,
  NavLink,
  useLocation,
  useNavigate,
} from "react-router-dom";
import {
  LayoutDashboard,
  ChartNoAxesCombined,
  Layers,
  MessagesSquare,
  AudioWaveform,
  Columns2,
  ShieldCheck,
  Sun,
  Moon,
  PanelLeft,
  SlidersHorizontal,
  X,
  ChevronRight,
  Menu,
  FlaskConical,
} from "lucide-react";
import { metric, type Call } from "./model";
import { generate } from "./synthetic";
import {
  affected,
  select,
  filters,
  safetyCoverage,
  type Filter,
} from "./analytics";
import { kpis, distinct, name, History } from "./shared";
import { Acoustics, Compare, Safety } from "./Comparisons";
import { Explorer, MetricDetail, Transcript } from "./Details";
import { Overview } from "./Overview";
import "./style.css";

import { fromV2 } from "./adapter";
import { modes, resolveMetric, type Mode } from "./provenance";

const locale =
  document.getElementById("evaluation")?.dataset.locale ??
  new URLSearchParams(window.location.search).get("locale");
const dataset = generate(undefined, locale === "de-DE" ? "de-DE" : "en-US");
type Evaluation = { calls: Call[]; notice?: string; scripted?: boolean };
function embeddedEvaluation(): Evaluation | undefined {
  const input = document.getElementById("evaluation");
  if (!input) return;
  if (input.dataset.scripted === "true")
    return {
      calls: [],
      scripted: true,
      notice: "Scripted conversation · No evaluation performed.",
    };
  try {
    return { calls: [fromV2(input.textContent)] };
  } catch {
    return { calls: [], notice: "Invalid evaluation · Results unavailable." };
  }
}
const evaluation = embeddedEvaluation();
const frame = document.querySelector<HTMLIFrameElement>("#replay");
function savedTheme() {
  try {
    return localStorage.theme === "dark";
  } catch {
    return false;
  }
}
const pages = [
  "Overview",
  "Metrics Explorer",
  "Evaluation Runs",
  "Conversation Explorer",
  "Acoustic Robustness",
  "Run Comparison",
  "Security & Safety",
];
const paths = [
  "/",
  "/metrics",
  "/runs",
  "/conversations",
  "/acoustics",
  "/compare",
  "/safety",
];
const icons = [
  LayoutDashboard,
  ChartNoAxesCombined,
  Layers,
  MessagesSquare,
  AudioWaveform,
  Columns2,
  ShieldCheck,
];
function Modal({
  children,
  close,
}: {
  children: ReactNode;
  close: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const d = ref.current!;
    d.showModal();
    return () => d.close();
  }, []);
  return (
    <dialog aria-label="Details" ref={ref} onCancel={close}>
      <button className="close" aria-label="Close" onClick={close}>
        <X size={18} />
      </button>
      {children}
    </dialog>
  );
}
function App({
  calls,
  mode,
  change,
  evaluation,
}: {
  calls: Call[];
  mode: Mode;
  change: (mode: Mode) => void;
  evaluation?: Evaluation;
}) {
  const nav = useNavigate(),
    loc = useLocation(),
    page = Math.max(0, paths.indexOf(loc.pathname));
  const params = new URLSearchParams(loc.search);
  const requested = params.get("metric") || "";
  const id =
    page === 3 && (metric(requested) || kpis.includes(requested))
      ? requested
      : "";
  const [dark, setDark] = useState(savedTheme),
    [collapsed, collapse] = useState(false),
    [mobile, menu] = useState(false),
    [show, toggle] = useState(false);
  const [f, set] = useState<Filter>({}),
    [q, search] = useState(""),
    [detail, open] = useState<Call | string>();
  const opener = useRef<HTMLButtonElement>(null);
  const drawer = useRef<HTMLElement>(null);
  const restore = useRef(false);
  useEffect(() => {
    if (!mobile) {
      if (restore.current) opener.current?.focus();
      restore.current = false;
      return;
    }
    restore.current = true;
    drawer.current?.querySelector("button")?.focus();
    const wide = window.matchMedia?.("(min-width: 901px)");
    const resize = () => {
      if (wide?.matches) menu(false);
    };
    wide?.addEventListener("change", resize);
    return () => wide?.removeEventListener("change", resize);
  }, [mobile]);
  const data = select(calls, f).sort(
    (a, b) => b.date.localeCompare(a.date) || b.id.localeCompare(a.id),
  );
  const drill = (id: string, unresolved = false) => {
    open(undefined);
    search("");
    nav("/conversations?metric=" + id + (unresolved ? "&unresolved=1" : ""));
  };
  const run = evaluation?.calls[0];
  const failed = run && (run.execution !== "completed" || !!run.error);
  const active = Object.values(f).filter(Boolean).length;
  const examples =
    mode === "Hybrid" &&
    !active &&
    !failed &&
    (evaluation?.scripted || run?.outcome)
      ? dataset
      : [];
  const sources = new Map<string, ReturnType<typeof resolveMetric>>();
  function resolve(key: string) {
    if (!sources.has(key)) sources.set(key, resolveMetric(data, examples, key));
    return sources.get(key)!;
  }
  const view = { data, open, inspect: open, drill, resolve };
  const unresolved = id === "TASK-002" && params.get("unresolved") === "1";
  const evidence =
    id === "TASK-002" && !unresolved
      ? resolve(id).calls.filter((c) => c.samples[id] != null)
      : id
        ? affected(resolve(id).calls, id)
        : data;
  const filtered = evidence.filter((c) =>
    [
      c.id,
      c.scenario,
      c.environment,
      c.judge,
      ...c.turns.map((t) => t.text + " " + t.event),
    ]
      .join(" ")
      .toLowerCase()
      .includes(q.toLowerCase()),
  );
  const demo = calls.some((c) => c.demo) || examples.length > 0;
  return (
    <div
      className={
        "app " +
        (dark ? "dark " : "") +
        (collapsed ? "mini " : "") +
        (mobile ? "mobile" : "")
      }
    >
      <aside
        id="navigation"
        ref={drawer}
        role={mobile ? "dialog" : undefined}
        aria-modal={mobile || undefined}
        aria-label="Workspace navigation"
        onKeyDown={(e) => {
          if (!mobile) return;
          if (e.key === "Escape") {
            e.preventDefault();
            menu(false);
          }
          if (e.key === "Tab") {
            const first = drawer.current?.querySelector("button");
            const last = drawer.current?.querySelector("a:last-of-type");
            if (e.shiftKey && e.target === first) {
              e.preventDefault();
              (last as HTMLElement)?.focus();
            } else if (!e.shiftKey && e.target === last) {
              e.preventDefault();
              first?.focus();
            }
          }
        }}
      >
        <div className="brand">
          <div className="brand-logo">
            <img
              src={import.meta.env.BASE_URL + "say-again-logo.png"}
              alt="Say-again"
              width="2172"
              height="724"
            />
          </div>
          <img
            className="brand-icon"
            src={import.meta.env.BASE_URL + "say-again-character.png"}
            alt="Say-again"
            width="652"
            height="652"
          />
          <button
            className="mobileOnly"
            aria-label="Close navigation"
            onClick={() => menu(false)}
          >
            <X />
          </button>
        </div>
        <small>Workspace</small>
        {pages.map((p, i) => {
          const Icon = icons[i];
          return (
            <NavLink
              end
              key={p}
              to={paths[i]}
              title={p}
              onClick={() => {
                menu(false);
                search("");
              }}
            >
              <Icon size={18} />
              <span>{p}</span>
            </NavLink>
          );
        })}
        <footer>
          <button
            onClick={() => collapse(!collapsed)}
            aria-label="Toggle sidebar"
          >
            <PanelLeft size={18} />
            <span>Collapse sidebar</span>
          </button>
        </footer>
      </aside>
      <main inert={mobile}>
        <header>
          <button
            ref={opener}
            aria-expanded={mobile}
            aria-controls="navigation"
            aria-label="Open navigation"
            className="mobileOnly"
            onClick={() => menu(true)}
          >
            <Menu />
          </button>
          Voice evaluation <ChevronRight size={14} /> <b>{pages[page]}</b>
          <span style={{ flex: 1 }} />
          {demo && (
            <span className="demo">
              <FlaskConical size={14} /> Demo Data
            </span>
          )}
          <button
            aria-label="Switch theme"
            onClick={() => {
              try {
                localStorage.theme = dark ? "light" : "dark";
              } catch {
                /* Storage can be disabled on file URLs. */
              }
              setDark(!dark);
            }}
          >
            {dark ? <Sun size={18} /> : <Moon size={18} />}
          </button>
        </header>
        <div className="body">
          <div className="controls">
            {frame && (
              <button
                onClick={() => {
                  document.getElementById("root")!.hidden = true;
                  frame.hidden = false;
                  frame.focus();
                }}
              >
                ← Back to replay
              </button>
            )}
            <label>
              Dashboard mode
              <select
                value={mode}
                onChange={(e) => {
                  if (id) nav("/conversations");
                  change(e.target.value as Mode);
                }}
              >
                {modes.map((m) => (
                  <option key={m}>{m}</option>
                ))}
              </select>
            </label>
          </div>
          {evaluation?.notice && <p role="status">{evaluation.notice}</p>}
          {run && (
            <p role="status">
              Synthetic Conversation · Execution {run.execution} · Task{" "}
              {run.outcome ?? "unassessed"}
              {failed
                ? " · Evaluation error or incomplete run"
                : !run.outcome
                  ? " · Missing required task evidence"
                  : ""}
            </p>
          )}
          {examples.length > 0 && (
            <p>
              Simulated metrics use a separate set of {examples.length}{" "}
              fictional calls. Run filters hide these examples.
            </p>
          )}
          <div className="row">
            <h1>{pages[page]}</h1>
            <button aria-expanded={show} onClick={() => toggle(!show)}>
              <SlidersHorizontal size={16} />
              Filters {active || ""}
            </button>
          </div>
          {calls.length > 0 && (
            <p>
              {calls[0]?.demo
                ? "Simulated · Illustrative only, including planned metrics. "
                : "Measured results · "}
              {data.length} calls · {data.filter((c) => c.outcome).length}{" "}
              judged · {safetyCoverage(data)} safety reviewed · — unavailable
            </p>
          )}
          {(show || active > 0) && (
            <div className="controls">
              {filters.map((key) =>
                show || f[key] ? (
                  <label key={key}>
                    {key === "id" ? "Run" : key}
                    {key === "from" || key === "to" ? (
                      <input
                        type="date"
                        value={f[key] ?? ""}
                        onChange={(e) => set({ ...f, [key]: e.target.value })}
                      />
                    ) : (
                      <select
                        value={f[key] ?? ""}
                        onChange={(e) => set({ ...f, [key]: e.target.value })}
                      >
                        <option value="">All</option>
                        {distinct(calls.map((c) => c[key])).map((x) => (
                          <option key={x}>{x}</option>
                        ))}
                      </select>
                    )}
                  </label>
                ) : null,
              )}
              <button onClick={() => set({})}>Reset</button>
            </div>
          )}
          {!data.length && !id && (
            <p role="status">
              {active
                ? "No calls match these filters."
                : "No measured calls loaded. Select Simulated only to explore the full demo."}
            </p>
          )}
          {id && (
            <p>
              {resolve(id).source} · {resolve(id).calls.length} source calls
            </p>
          )}
          {page === 0 && <Overview {...view} />}
          {page === 1 && <Explorer {...view} />}
          {(page === 2 || page === 3) && (
            <section>
              <div className="controls">
                <input
                  aria-label="Search conversations"
                  placeholder="Search runs and transcripts"
                  value={q}
                  onChange={(e) => search(e.target.value)}
                />
                {filtered.length} calls{" "}
                {id && (
                  <button onClick={() => nav("/conversations")}>
                    {unresolved ? "Unresolved tasks" : name(id)} <X size={14} />
                  </button>
                )}
              </div>
              <History id={id} data={filtered} open={open} />
            </section>
          )}
          {page === 4 && <Acoustics {...view} />}
          {page === 5 && <Compare {...view} calls={calls} />}
          {page === 6 && <Safety {...view} />}
        </div>
      </main>
      {detail && (
        <Modal close={() => open(undefined)}>
          {typeof detail === "string" ? (
            <MetricDetail
              id={detail}
              data={resolve(detail).calls}
              drill={drill}
            />
          ) : (
            <Transcript c={detail} id={id} />
          )}
        </Modal>
      )}
    </div>
  );
}
export function Dashboard({
  calls = dataset,
  evaluation,
}: {
  calls?: Call[];
  evaluation?: Evaluation;
}) {
  const [mode, change] = useState<Mode>("Hybrid");
  if (evaluation)
    calls = mode === "Simulated only" ? dataset : evaluation.calls;
  else if (mode === "Measured only") calls = calls.filter((c) => !c.demo);
  else if (mode === "Simulated only") calls = dataset;
  if (calls.some((c) => c.demo) && calls.some((c) => !c.demo))
    return (
      <div className="app">
        <section role="alert">
          Mixed data sources unavailable. Load demo and actual calls separately.
        </section>
      </div>
    );
  return (
    <HashRouter>
      <App
        key={mode}
        calls={calls}
        mode={mode}
        change={change}
        evaluation={evaluation}
      />
    </HashRouter>
  );
}
const root = document.getElementById("root");
if (root) {
  const app = createRoot(root);
  function showResults() {
    if (frame) frame.hidden = true;
    root!.hidden = false;
    app.render(<Dashboard evaluation={evaluation} />);
    if (frame) root!.focus();
  }
  if (frame) window.addEventListener("show-results", showResults);
  else showResults();
}
