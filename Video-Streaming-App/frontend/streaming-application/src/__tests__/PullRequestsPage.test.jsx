import { afterEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import PullRequestsPage from "../pages/PullRequestsPage";

const AWAITING_PR = {
  id: "pr-1",
  incident_id: "incident-1",
  service: "video-streaming-app-backend",
  root_cause_summary: "Missing null check in the upload handler",
  attempt_number: 1,
  diff: "--- a/routes/uploadRoute.js\n+++ b/routes/uploadRoute.js\n",
  github_pr_number: 101,
  github_pr_url: "local-fake-github://pulls/101",
  review_decision: null,
  review_rationale: null,
  feedback_notes: null,
  merged_at: null,
  created_at: "2026-07-24T00:00:00+00:00",
  incident_status: "pr_raised",
  is_mocked: true,
};

const jsonResponse = (body, ok = true) => ({
  ok,
  json: async () => body,
});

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

describe("PullRequestsPage", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("shows an honest empty state when there are no pull requests yet", async () => {
    mockFetchSequence([["/pull-requests", () => jsonResponse([])]]);

    render(<PullRequestsPage />);

    expect(await screen.findByText(/No pull requests yet/)).toBeInTheDocument();
  });

  it("shows the mocked-GitHub disclosure banner (hackathon scope, no real GitHub)", async () => {
    mockFetchSequence([["/pull-requests", () => jsonResponse([])]]);

    render(<PullRequestsPage />);

    expect(await screen.findByText(/Mocked for hackathon purposes/)).toBeInTheDocument();
  });

  it("lists a real PR and shows its real diff and root cause when selected", async () => {
    mockFetchSequence([["/pull-requests", () => jsonResponse([AWAITING_PR])]]);

    render(<PullRequestsPage />);

    expect(await screen.findByText("video-streaming-app-backend")).toBeInTheDocument();
    expect(await screen.findByText("Missing null check in the upload handler")).toBeInTheDocument();
    expect(screen.getByText(/uploadRoute\.js/)).toBeInTheDocument();
    // Appears once in the list badge and once in the detail badge.
    expect(screen.getAllByText("Awaiting review")).toHaveLength(2);
  });

  it("shows Approve/Request changes only while the PR is genuinely awaiting review", async () => {
    const decided = { ...AWAITING_PR, review_decision: "approved", review_rationale: "Ship it." };
    mockFetchSequence([["/pull-requests", () => jsonResponse([decided])]]);

    render(<PullRequestsPage />);

    await screen.findByText("video-streaming-app-backend");
    expect(screen.queryByText("Approve & merge")).not.toBeInTheDocument();
    expect(screen.getByText(/Ship it\./)).toBeInTheDocument();
  });

  it("approving calls the approve endpoint and refreshes the list", async () => {
    let approved = false;
    mockFetchSequence([
      [
        "/pull-requests",
        () =>
          jsonResponse([
            approved ? { ...AWAITING_PR, review_decision: "approved" } : AWAITING_PR,
          ]),
      ],
      [
        (url, options) => url === "/pull-requests/pr-1/approve" && options.method === "POST",
        () => {
          approved = true;
          return jsonResponse({ status: "approved", incident_status: "deploying" });
        },
      ],
    ]);

    render(<PullRequestsPage />);
    const approveButton = await screen.findByText("Approve & merge");

    fireEvent.click(approveButton);

    await waitFor(() => expect(screen.queryByText("Approve & merge")).not.toBeInTheDocument());
  });

  it("rejecting requires feedback text before the button is enabled", async () => {
    mockFetchSequence([["/pull-requests", () => jsonResponse([AWAITING_PR])]]);

    render(<PullRequestsPage />);
    await screen.findByText("video-streaming-app-backend");

    const rejectButton = screen.getByText("Request changes");
    expect(rejectButton).toBeDisabled();

    fireEvent.change(screen.getByPlaceholderText(/What needs to change/), {
      target: { value: "Scope is too broad." },
    });
    expect(rejectButton).not.toBeDisabled();
  });
});
