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

describe("IncidentsPage — Simulate an incident (test trigger)", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("shows the simulate-incident button so a demo can run the flow without curl", async () => {
    mockFetchSequence([["/incidents", () => jsonResponse([])]]);

    renderPage();

    expect(await screen.findByText("Simulate an incident (test)")).toBeInTheDocument();
  });

  it("calling it hits the real dev-trigger endpoint and refreshes the incident list", async () => {
    let simulated = false;
    mockFetchSequence([
      [
        "/incidents",
        () =>
          jsonResponse(
            simulated
              ? [{ id: "incident-1", status: "received", service: "video-streaming-app-backend" }]
              : []
          ),
      ],
      [
        (url, options) => url === "/dev/simulate-incident" && options.method === "POST",
        () => {
          simulated = true;
          return jsonResponse({ incident_id: "incident-1", deduplicated: false });
        },
      ],
      ["/incidents/incident-1", () => jsonResponse({ id: "incident-1", status: "received" })],
    ]);

    renderPage();
    const button = await screen.findByText("Simulate an incident (test)");

    fireEvent.click(button);

    await waitFor(() => expect(screen.getByText("video-streaming-app-backend")).toBeInTheDocument());
  });

  it("shows a real error instead of pretending the simulation succeeded", async () => {
    mockFetchSequence([
      ["/incidents", () => jsonResponse([])],
      [
        (url, options) => url === "/dev/simulate-incident" && options.method === "POST",
        () => jsonResponse({ error: "fake-signoz has no log evidence" }, false),
      ],
    ]);

    renderPage();
    const button = await screen.findByText("Simulate an incident (test)");

    fireEvent.click(button);

    expect(await screen.findByText("fake-signoz has no log evidence")).toBeInTheDocument();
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
    deployment: null,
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
