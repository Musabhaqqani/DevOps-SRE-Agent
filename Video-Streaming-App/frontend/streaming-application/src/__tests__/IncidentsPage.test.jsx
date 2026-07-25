import { afterEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import IncidentsPage from "../pages/IncidentsPage";
import { IncidentsProvider } from "../context/IncidentsContext";

const jsonResponse = (body, ok = true) => ({ ok, json: async () => body });

function mockFetchSequence(handlers) {
  vi.stubGlobal(
    "fetch",
    vi.fn((url, options) => {
      const handler = handlers.find(([matcher]) =>
        typeof matcher === "string" ? url === matcher : matcher(url, options)
      );
      if (!handler) throw new Error(`Unhandled fetch: ${url}`);
      return Promise.resolve(handler[1]());
    })
  );
}

const renderPage = (props = {}) =>
  render(
    <IncidentsProvider>
      <IncidentsPage {...props} />
    </IncidentsProvider>
  );

describe("IncidentsPage — Stress test panel", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("shows the stress test panel so a demo can induce real load without curl", async () => {
    mockFetchSequence([["/incidents", () => jsonResponse([])]]);

    renderPage();

    expect(await screen.findByText("Run stress test")).toBeInTheDocument();
  });

  it("running it hits the real stress-test endpoint and shows the run summary", async () => {
    mockFetchSequence([
      ["/incidents", () => jsonResponse([])],
      [
        (url, options) => url === "/api/v1/dev/stress-test/run" && options.method === "POST",
        () =>
          jsonResponse({
            requests: 120,
            errors: 10,
            errorRate: 0.083,
            avgLatencyMs: 45,
            p95LatencyMs: 90,
            incidentReported: false,
            incidentId: null,
          }),
      ],
    ]);

    renderPage();
    const button = await screen.findByText("Run stress test");

    fireEvent.click(button);

    expect(await screen.findByText(/120 requests/)).toBeInTheDocument();
    expect(screen.getByText(/No threshold breach/)).toBeInTheDocument();
  });

  it("when a threshold is breached, refreshes the incident list and jumps to the reported incident", async () => {
    let reported = false;
    mockFetchSequence([
      [
        "/incidents",
        () =>
          jsonResponse(
            reported
              ? [{ id: "incident-1", status: "received", service: "video-streaming-app-backend" }]
              : []
          ),
      ],
      [
        (url, options) => url === "/api/v1/dev/stress-test/run" && options.method === "POST",
        () => {
          reported = true;
          return jsonResponse({
            requests: 200,
            errors: 150,
            errorRate: 0.75,
            avgLatencyMs: 30,
            p95LatencyMs: 60,
            incidentReported: true,
            incidentId: "incident-1",
          });
        },
      ],
      ["/incidents/incident-1", () => jsonResponse({ id: "incident-1", status: "received" })],
    ]);

    renderPage();
    const button = await screen.findByText("Run stress test");

    fireEvent.click(button);

    expect(await screen.findByText(/a real incident was reported/)).toBeInTheDocument();
    await waitFor(() => expect(screen.getByText("video-streaming-app-backend")).toBeInTheDocument());
  });

  it("shows a real error instead of pretending the run succeeded", async () => {
    mockFetchSequence([
      ["/incidents", () => jsonResponse([])],
      [
        (url, options) => url === "/api/v1/dev/stress-test/run" && options.method === "POST",
        () => jsonResponse({ error: "scenario must be one of: cpu, memory, latency, error" }, false),
      ],
    ]);

    renderPage();
    const button = await screen.findByText("Run stress test");

    fireEvent.click(button);

    expect(await screen.findByText(/scenario must be one of/)).toBeInTheDocument();
  });
});

describe("IncidentsPage — pull request link", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  const INCIDENT_SUMMARY = { id: "incident-1", status: "pr_raised", service: "video-streaming-app-backend" };
  const INCIDENT_DETAIL = {
    id: "incident-1",
    status: "pr_raised",
    service: "video-streaming-app-backend",
    attempt_count: 0,
    evidence: null,
    fix_proposals: [],
    pull_request: {
      id: "pr-1",
      github_pr_url: "github://pulls/101",
      review_decision: null,
      review_rationale: null,
    },
  };

  it("navigates to the internal Pull Requests page instead of a dead local-fake-github:// link", async () => {
    mockFetchSequence([
      ["/incidents", () => jsonResponse([INCIDENT_SUMMARY])],
      ["/incidents/incident-1", () => jsonResponse(INCIDENT_DETAIL)],
    ]);
    const onNavigate = vi.fn();

    renderPage({ onNavigate, routeParam: "incident-1" });

    const link = await screen.findByText("github://pulls/101");
    // A real <a href="local-fake-github://..."> is a dead link no browser
    // can navigate — this must be a button that routes inside the app.
    expect(link.tagName).toBe("BUTTON");

    fireEvent.click(link);

    expect(onNavigate).toHaveBeenCalledWith("pull-requests", "pr-1");
  });

  it("selects the incident named in routeParam instead of always the newest", async () => {
    const other = { id: "incident-2", status: "resolved", service: "other-service" };
    mockFetchSequence([
      ["/incidents", () => jsonResponse([other, INCIDENT_SUMMARY])],
      ["/incidents/incident-1", () => jsonResponse(INCIDENT_DETAIL)],
    ]);

    renderPage({ routeParam: "incident-1" });

    // The deep-linked incident's detail loads, not the newest one's.
    expect(await screen.findByText("github://pulls/101")).toBeInTheDocument();
  });
});
