// @vitest-environment jsdom
import { expect, test, vi, beforeEach, afterEach } from "vitest";
import {
  cleanup,
  render,
  screen,
  fireEvent,
  within,
} from "@testing-library/react";
import { Transcript } from "./Details";
import { Dashboard } from "./main";
import { generate } from "./synthetic";
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});
beforeEach(() => {
  window.history.replaceState(null, "", "/#/");
  vi.stubGlobal(
    "ResizeObserver",
    class {
      observe() {}
      disconnect() {}
      unobserve() {}
    },
  );
  HTMLDialogElement.prototype.showModal = function () {
    this.open = true;
  };
  HTMLDialogElement.prototype.close = function () {
    this.open = false;
  };
});
test("filter, inspect a metric, drill down to a cited repeat and switch themes", () => {
  const { container } = render(<Dashboard />);
  fireEvent.click(screen.getByText("Filters"));
  fireEvent.change(screen.getByLabelText(/version/), {
    target: { value: "v1.1" },
  });
  expect(screen.getByText(/125 calls/)).toBeTruthy();
  fireEvent.click(screen.getByTitle("Metrics Explorer"));
  expect(screen.getByText("96 metrics")).toBeTruthy();
  fireEvent.click(screen.getByText("Say Again Rate"));
  expect(screen.getByText("Required evidence")).toBeTruthy();
  fireEvent.click(screen.getByText("Explore calls"));
  fireEvent.click(screen.getAllByRole("button", { name: /RUN-/ })[0]);
  expect(
    within(screen.getByRole("dialog")).getByText(/repetition/i),
  ).toBeTruthy();
  fireEvent.click(screen.getByLabelText("Close"));
  const toggle = screen.getByRole("button", {
    name: "Dark mode",
    pressed: false,
  });
  fireEvent.click(toggle);
  expect(toggle.getAttribute("aria-pressed")).toBe("true");
  expect(container.querySelector(".dark")).toBeTruthy();
  expect(localStorage.theme).toBe("dark");
  // A replay switch must also update a dashboard that is already mounted.
  document.documentElement.classList.remove("dark");
  fireEvent(window, new Event("theme-change"));
  expect(container.querySelector(".dark")).toBeNull();
  expect(toggle.getAttribute("aria-pressed")).toBe("false");
  localStorage.removeItem("theme");
});
test("P2-03: reject mixed datasets before rendering any content", () => {
  const c = generate()[0];
  render(<Dashboard calls={[c, { ...c, demo: false, id: "private" }]} />);
  expect(screen.getByRole("alert").textContent).toContain("Mixed data sources");
  expect(screen.queryByText("Demo Data")).toBeNull();
  expect(screen.queryByText("private")).toBeNull();
});
test("P2-05: navigation contains focus, closes on Escape and restores the opener", () => {
  render(<Dashboard />);
  const open = screen.getByLabelText("Open navigation");
  fireEvent.click(open);
  const close = screen.getByLabelText("Close navigation");
  expect(document.activeElement).toBe(close);
  expect(open.getAttribute("aria-expanded")).toBe("true");
  expect(open.closest("main")?.hasAttribute("inert")).toBe(true);
  fireEvent.keyDown(close, { key: "Tab", shiftKey: true });
  const last = screen.getByTitle("Security & Safety");
  expect(document.activeElement).toBe(last);
  fireEvent.keyDown(last, { key: "Tab" });
  expect(document.activeElement).toBe(close);
  fireEvent.keyDown(close, { key: "Escape" });
  expect(document.activeElement).toBe(open);
  expect(open.getAttribute("aria-expanded")).toBe("false");
});
test("P2-06: daily values follow metric selection, and both acoustic series have labels", () => {
  const calls = generate().slice(0, 5);
  render(<Dashboard calls={calls} />);
  fireEvent.click(screen.getByText(/Trend data/));
  const trend = screen.getByText(/Trend data/).parentElement!;
  expect(within(trend).getByText(calls[0].date)).toBeTruthy();
  fireEvent.change(screen.getByLabelText("Trend metric"), {
    target: { value: "PERF-006" },
  });
  expect(within(trend).getByText(/^\d[\d,]* ms$/)).toBeTruthy();
  fireEvent.click(screen.getByTitle("Acoustic Robustness"));
  expect(screen.getByText("Completion loss (pp)")).toBeTruthy();
  expect(screen.getByText("Word error increase (pp)")).toBeTruthy();
});
test("P1-02: no safety verdicts never render clean severity totals", () => {
  render(<Dashboard calls={generate().filter((c) => !c.outcome)} />);
  expect(
    screen.getByText("Critical issues").parentElement?.textContent,
  ).toContain("Unavailable");
  fireEvent.click(screen.getByTitle("Security & Safety"));
  expect(screen.getByText(/Safety assessment unavailable/)).toBeTruthy();
});
test("P1-01 and P1-04: show per-metric coverage and a single cross-batch regression", () => {
  render(<Dashboard />);
  fireEvent.click(screen.getByTitle("Run Comparison"));
  const task = screen.getByText("Success rate").closest("tr")!;
  expect(within(task).getByText("116")).toBeTruthy();
  const regression = screen.getByText("Regression rate").closest("tr")!;
  expect(regression.textContent).toMatch(/Batch 1 → Batch 2 · [\d.]+%/);
});

test("Hybrid keeps measured task results and simulated drill-downs separate", () => {
  const measured = {
    ...generate()[0],
    demo: false,
    id: "evaluated",
    execution: "completed",
    outcome: "failed" as const,
    samples: { "TASK-002": [0, 1] as [number, number] },
  };
  render(<Dashboard evaluation={{ calls: [measured] }} />);
  const mode = () =>
    screen.getByLabelText("Dashboard mode") as HTMLSelectElement;
  expect(mode().value).toBe("Hybrid");
  expect(screen.getByText(/Execution completed · Task failed/)).toBeTruthy();
  const card = (name: string) =>
    screen.getByText(name, { selector: ".kpis span" }).closest("button")!;
  expect(card("Task completion").textContent).toContain("0%Measured");
  expect(card("Say Again Rate").textContent).toContain("Simulated");
  fireEvent.click(card("Say Again Rate"));
  expect(screen.getByText(/Simulated · 250 source calls/)).toBeTruthy();
  expect(screen.queryByText("evaluated")).toBeNull();
  fireEvent.change(mode(), { target: { value: "Measured only" } });
  fireEvent.click(screen.getByTitle("Overview"));
  expect(card("Say Again Rate").textContent).toContain("Unavailable");
  expect(screen.queryByText("Demo Data")).toBeNull();
  fireEvent.change(mode(), { target: { value: "Simulated only" } });
  expect(card("Task completion").textContent).toContain("Simulated");
  expect(screen.getByText(/250 calls/)).toBeTruthy();
  expect(screen.queryByText(/Execution completed · Task failed/)).toBeNull();
  fireEvent.change(mode(), { target: { value: "Measured only" } });
  expect(screen.getByText(/Execution completed · Task failed/)).toBeTruthy();
});

test("incomplete execution and missing judgments never trigger illustrative substitution", () => {
  for (const execution of ["timeout", "completed"]) {
    const run = {
      ...generate()[0],
      demo: false,
      execution,
      outcome: undefined,
      samples: {},
    };
    render(<Dashboard evaluation={{ calls: [run] }} />);
    expect(screen.getByRole("status").textContent).toContain(
      execution === "timeout" ? "Evaluation error" : "Missing required",
    );
    expect(screen.queryByText("Demo Data")).toBeNull();
    expect(
      screen.getByText("Task completion", { selector: ".kpis span" })
        .parentElement?.textContent,
    ).toContain("Unavailable");
    cleanup();
  }
});

test("task KPI opens successful evidence while Needs attention excludes it", () => {
  const run = {
    ...generate()[0],
    demo: false,
    id: "judged-success",
    execution: "completed",
    outcome: "completed" as const,
    samples: { "TASK-002": [1, 1] as [number, number] },
    judge: "Termin bestätigt",
  };
  render(<Dashboard evaluation={{ calls: [run] }} />);
  fireEvent.click(
    screen.getByText("Task completion", { selector: ".kpis span" }),
  );
  fireEvent.click(screen.getByText("judged-success"));
  expect(screen.getByRole("dialog").textContent).toContain("Termin bestätigt");
  fireEvent.click(screen.getByLabelText("Close"));
  fireEvent.click(screen.getByTitle("Overview"));
  fireEvent.click(screen.getByText("Unresolved or partial tasks"));
  expect(screen.queryByText("judged-success")).toBeNull();
});
test("timeout chart counts one technical failure without a raw status slice", () => {
  const run = {
    ...generate()[0],
    demo: false,
    execution: "timeout",
    outcome: undefined,
    samples: {},
  };
  const { container } = render(<Dashboard evaluation={{ calls: [run] }} />);
  const labels = Array.from(
    container.querySelectorAll(".legend"),
    (el) => el.textContent,
  );
  expect(labels).toContain("Technical failure1");
  expect(labels).not.toContain("timeout1");
});

test.each(["en-US", "de-DE"] as const)(
  "transcript uses %s for spoken turns",
  (locale) => {
    const call = generate(undefined, locale)[0];
    const { container } = render(<Transcript c={call} />);
    expect(
      container.querySelectorAll("article div[lang='" + locale + "']"),
    ).toHaveLength(call.turns.length);
  },
);
