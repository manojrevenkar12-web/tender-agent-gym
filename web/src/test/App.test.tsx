import { describe, expect, it, vi, afterEach } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { App } from "../app/App";
import fixture from "./report.fixture.json";

afterEach(() => vi.restoreAllMocks());

function mockFetch(body: unknown, status = 200) {
  vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify(body), { status }) as Response);
}

describe("console", () => {
  it("shows a skeleton while loading", () => {
    vi.spyOn(globalThis, "fetch").mockReturnValue(new Promise(() => {}));
    render(<App />);
    expect(screen.getByRole("status", { name: "Loading the report" })).toBeTruthy();
  });

  it("explains how to make results when there are none", async () => {
    mockFetch({}, 404);
    render(<App />);
    expect(await screen.findByText("No results yet")).toBeTruthy();
  });

  it("offers a retry when the report fails", async () => {
    vi.spyOn(globalThis, "fetch").mockRejectedValueOnce(new Error("network down"));
    render(<App />);
    expect(await screen.findByText("The report did not load")).toBeTruthy();
    mockFetch(fixture);
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText("Every lane priced. No quote taken on trust.")).toBeTruthy();
  });

  it("renders every section from the report", async () => {
    mockFetch(fixture);
    render(<App />);
    expect(await screen.findByText("Every design, the same quarter")).toBeTruthy();
    expect(screen.getByText("Take one part away")).toBeTruthy();
    expect(screen.getByText("Claims written before the held-out run")).toBeTruthy();
    expect(screen.getAllByText("The tender agent").length).toBeGreaterThan(0);
  });

  it("re-sorts designs when the metric changes", async () => {
    mockFetch(fixture);
    render(<App />);
    const tab = await screen.findByRole("tab", { name: "Analyst hours" });
    await userEvent.click(tab);
    expect(tab.getAttribute("aria-selected")).toBe("true");
    expect(screen.getByRole("list", { name: "Analyst hours" })).toBeTruthy();
  });
});
