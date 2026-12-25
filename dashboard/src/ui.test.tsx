// @vitest-environment jsdom
import { expect, test, vi, beforeEach, afterEach } from "vitest";
import {
  cleanup,
  render,
  screen,
  fireEvent,
  within,
} from "@testing-library/react";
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
  fireEvent.click(screen.getByLabelText("Switch theme"));
  expect(container.querySelector(".dark")).toBeTruthy();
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
