import { afterEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import PullRequestsPage from "../pages/PullRequestsPage";

const AWAITING_PR = {
  id: "pr-1",
  incident_id: "incident-1",
  service: "video-streaming-app-backend",
  root_cause_summary: "Missing null check in the upload handler",
  attempt_number: 1,
  diff:
    "--- a/routes/uploadRoute.js\n+++ b/routes/uploadRoute.js\n@@ -26,6 +26,9 @@\n export const handleUpload = (req, res) => {\n+  if (!req.file) {\n+    return res.status(400).json({ error: \"No file uploaded\" });\n+  }\n   const lessonId = uuidv4();\n",
  github_pr_number: 101,
  github_pr_url: "github://pulls/101",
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

  it("lists a real PR and shows its real root cause on the Conversation tab", async () => {
    mockFetchSequence([["/pull-requests", () => jsonResponse([AWAITING_PR])]]);

    render(<PullRequestsPage />);

    expect(await screen.findByText("Fix: video-streaming-app-backend")).toBeInTheDocument();
    expect(await screen.findByText("Missing null check in the upload handler")).toBeInTheDocument();
    expect(screen.getByText("Awaiting review")).toBeInTheDocument();
  });

  it("shows the real parsed diff on the Files changed tab", async () => {
    mockFetchSequence([["/pull-requests", () => jsonResponse([AWAITING_PR])]]);

    render(<PullRequestsPage />);
    const filesTab = await screen.findByText("Files changed");

    fireEvent.click(filesTab);

    expect(await screen.findByText("routes/uploadRoute.js")).toBeInTheDocument();
    expect(screen.getByText(/No file uploaded/)).toBeInTheDocument();
  });

  it("shows Merge/Request changes only while the PR is genuinely awaiting review", async () => {
    const decided = {
      ...AWAITING_PR,
      review_decision: "approved",
      review_rationale: "Ship it.",
      incident_status: "reviewed",
    };
    mockFetchSequence([["/pull-requests", () => jsonResponse([decided])]]);

    render(<PullRequestsPage />);

    // Wait for something that only renders once `selected` is actually set
    // (not just the list item, which renders regardless of selection) —
    // otherwise the queries below can race the auto-select effect.
    await screen.findByText("Ship it.");
    expect(screen.queryByText("Merge pull request")).not.toBeInTheDocument();
  });

  it("after merging, prompts to trigger a build rather than deploying automatically", async () => {
    const merged = {
      ...AWAITING_PR,
      review_decision: "approved",
      review_rationale: "Ship it.",
      incident_status: "reviewed",
    };
    mockFetchSequence([["/pull-requests", () => jsonResponse([merged])]]);

    render(<PullRequestsPage />);

    expect(await screen.findByText("Trigger build")).toBeInTheDocument();
    expect(screen.getByText(/No build has run yet/)).toBeInTheDocument();
    expect(screen.queryByText("View build in Pipeline →")).not.toBeInTheDocument();
  });

  it("clicking Trigger build calls the trigger-build endpoint, not deploy-on-merge", async () => {
    let triggered = false;
    mockFetchSequence([
      [
        "/pull-requests",
        () =>
          jsonResponse([
            {
              ...AWAITING_PR,
              review_decision: "approved",
              incident_status: triggered ? "deploying" : "reviewed",
            },
          ]),
      ],
      [
        (url, options) => url === "/pull-requests/pr-1/trigger-build" && options.method === "POST",
        () => {
          triggered = true;
          return jsonResponse({
            status: "build_triggered",
            incident_status: "deploying",
            deployment_id: "deploy-1",
          });
        },
      ],
    ]);

    render(<PullRequestsPage onNavigate={() => {}} />);
    const triggerButton = await screen.findByText("Trigger build");

    fireEvent.click(triggerButton);

    await waitFor(() => expect(screen.queryByText("Trigger build")).not.toBeInTheDocument());
    expect(screen.getByText("View build in Pipeline →")).toBeInTheDocument();
  });

  it("once a build is already running, shows a link to the Pipeline tab instead of Trigger build", async () => {
    const deploying = {
      ...AWAITING_PR,
      review_decision: "approved",
      review_rationale: "Ship it.",
      incident_status: "deploying",
    };
    mockFetchSequence([["/pull-requests", () => jsonResponse([deploying])]]);

    render(<PullRequestsPage onNavigate={() => {}} />);

    expect(await screen.findByText("View build in Pipeline →")).toBeInTheDocument();
    expect(screen.queryByText("Trigger build")).not.toBeInTheDocument();
  });

  it("approving calls the approve endpoint and refreshes the list", async () => {
    let approved = false;
    mockFetchSequence([
      [
        "/pull-requests",
        () =>
          jsonResponse([
            approved
              ? { ...AWAITING_PR, review_decision: "approved", incident_status: "reviewed" }
              : AWAITING_PR,
          ]),
      ],
      [
        (url, options) => url === "/pull-requests/pr-1/approve" && options.method === "POST",
        () => {
          approved = true;
          return jsonResponse({ status: "approved", incident_status: "reviewed" });
        },
      ],
    ]);

    render(<PullRequestsPage />);
    const mergeButton = await screen.findByText("Merge pull request");

    fireEvent.click(mergeButton);

    await waitFor(() => expect(screen.queryByText("Merge pull request")).not.toBeInTheDocument());
  });

  it("attributes the merge to whoever is entered as the reviewer at the moment of clicking", async () => {
    let approveBody = null;
    mockFetchSequence([
      ["/pull-requests", () => jsonResponse([AWAITING_PR])],
      [
        (url, options) => {
          if (url !== "/pull-requests/pr-1/approve" || options.method !== "POST") return false;
          approveBody = JSON.parse(options.body);
          return true;
        },
        () => jsonResponse({ status: "approved", incident_status: "reviewed" }),
      ],
    ]);

    render(<PullRequestsPage />);
    const mergeButton = await screen.findByText("Merge pull request");

    fireEvent.change(screen.getByLabelText("Reviewing as"), { target: { value: "Jordan" } });
    fireEvent.click(mergeButton);

    await waitFor(() => expect(approveBody).not.toBeNull());
    expect(approveBody.rationale).toBe("Approved by Jordan.");
  });

  it("rejecting requires feedback text before the button is enabled", async () => {
    mockFetchSequence([["/pull-requests", () => jsonResponse([AWAITING_PR])]]);

    render(<PullRequestsPage />);
    const rejectButton = await screen.findByText("Request changes");
    expect(rejectButton).toBeDisabled();

    fireEvent.change(screen.getByPlaceholderText(/what needs to change/i), {
      target: { value: "Scope is too broad." },
    });
    expect(rejectButton).not.toBeDisabled();
  });

  it("rejecting closes the PR then sends the reviewer to watch the retry on the Incidents tab", async () => {
    let rejectBody = null;
    mockFetchSequence([
      ["/pull-requests", () => jsonResponse([AWAITING_PR])],
      [
        (url, options) => {
          if (url !== "/pull-requests/pr-1/reject" || options.method !== "POST") return false;
          rejectBody = JSON.parse(options.body);
          return true;
        },
        () => jsonResponse({ status: "rejected", incident_status: "reviewed" }),
      ],
    ]);
    const onNavigate = vi.fn();

    render(<PullRequestsPage onNavigate={onNavigate} />);
    const rejectButton = await screen.findByText("Request changes");
    fireEvent.change(screen.getByPlaceholderText(/what needs to change/i), {
      target: { value: "Scope is too broad." },
    });
    fireEvent.click(rejectButton);

    await waitFor(() => expect(onNavigate).toHaveBeenCalledWith("incidents", "incident-1"));
    expect(rejectBody.feedback_notes).toBe("Scope is too broad.");
  });

  it("deep-links to a specific PR via routeParam instead of always defaulting to the newest", async () => {
    const otherPr = {
      ...AWAITING_PR,
      id: "pr-2",
      incident_id: "zzzzzzzz-other",
      github_pr_number: 102,
    };
    mockFetchSequence([["/pull-requests", () => jsonResponse([otherPr, AWAITING_PR])]]);

    render(<PullRequestsPage routeParam="pr-1" />);

    await screen.findByText("#101 opened by sre-agent · attempt 1");
    // The deep-linked PR (#101, second in the list) is the one actually
    // selected, not the newest (#102, first in the list).
    expect(screen.getByText(/fix\/incident/)).toBeInTheDocument();
    expect(screen.queryByText(/fix\/zzzzzzzz/)).not.toBeInTheDocument();
  });
});
