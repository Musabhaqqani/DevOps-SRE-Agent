import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import IncidentPipelineStepper from "../components/IncidentPipelineStepper";
import { INCIDENT_PIPELINE_STAGES } from "../lib/incidentPipeline";

describe("IncidentPipelineStepper", () => {
  it("renders every stage label for a real incident status", () => {
    render(<IncidentPipelineStepper incident={{ status: "analyzing" }} />);

    INCIDENT_PIPELINE_STAGES.forEach((stage) => {
      expect(screen.getByText(stage.label)).toBeInTheDocument();
    });
  });

  it("marks only the incident's actual current stage as in progress", () => {
    render(<IncidentPipelineStepper incident={{ status: "validating" }} />);

    const badges = screen.getAllByText("In progress", { selector: "span" });
    expect(badges).toHaveLength(1);
    expect(screen.getByText("Validating in sandbox").closest("li")).toContainElement(badges[0]);
  });

  it("marks stages before the current one done, and never marks later stages done", () => {
    render(<IncidentPipelineStepper incident={{ status: "pr_raised" }} />);

    const beforeIndex = INCIDENT_PIPELINE_STAGES.findIndex((s) => s.key === "pr_raised");
    INCIDENT_PIPELINE_STAGES.forEach((stage, index) => {
      const item = screen.getByText(stage.label).closest("li");
      if (index < beforeIndex) {
        expect(item).toHaveTextContent("Done");
      } else if (index > beforeIndex) {
        expect(item).not.toHaveTextContent("Done");
        expect(item).not.toHaveTextContent("In progress");
      }
    });
  });

  it("shows a real recorded root cause summary on the analyzing stage, never a fabricated one", () => {
    render(
      <IncidentPipelineStepper
        incident={{ status: "analyzing", root_cause_summary: "Upload worker OOM on large files" }}
      />
    );

    expect(screen.getByText("Upload worker OOM on large files")).toBeInTheDocument();
  });

  it("does not show a root cause summary that was never fetched", () => {
    render(<IncidentPipelineStepper incident={{ status: "analyzing", root_cause_summary: null }} />);

    expect(screen.queryByText(/OOM/)).not.toBeInTheDocument();
  });

  it("renders an escalation banner instead of the stepper when escalated, without fabricating a stage", () => {
    render(
      <IncidentPipelineStepper
        incident={{ status: "escalated", attempt_count: 3, root_cause_summary: "Repeated 500s" }}
      />
    );

    expect(screen.getByText("Escalated to on-call")).toBeInTheDocument();
    expect(screen.getByText("Repeated 500s")).toBeInTheDocument();
    INCIDENT_PIPELINE_STAGES.forEach((stage) => {
      expect(screen.queryByText(stage.label)).not.toBeInTheDocument();
    });
  });

  it("shows the real error evidence and attempt history when escalated", () => {
    render(
      <IncidentPipelineStepper
        incident={{
          status: "escalated",
          attempt_count: 3,
          root_cause_summary: "Repeated 500s",
          evidence: {
            logs: [
              {
                message: "TypeError: Cannot read properties of undefined (reading 'id')",
                severity: "error",
              },
            ],
          },
          fix_proposals: [
            {
              attempt_number: 1,
              diff: "# fix proposal for video-streaming-app-backend\n",
              validation_result: "failed_repro",
              validation_notes: "git: not found",
            },
            {
              attempt_number: 2,
              diff: "# fix proposal for video-streaming-app-backend — revised\n",
              validation_result: "failed_repro",
              validation_notes: "git: not found",
            },
          ],
        }}
      />
    );

    expect(screen.getByText("What went wrong")).toBeInTheDocument();
    expect(
      screen.getByText("TypeError: Cannot read properties of undefined (reading 'id')")
    ).toBeInTheDocument();

    expect(screen.getByText("Suggested fix — attempt history")).toBeInTheDocument();
    expect(screen.getByText("Attempt 1")).toBeInTheDocument();
    expect(screen.getByText("Attempt 2")).toBeInTheDocument();
    expect(screen.getAllByText("git: not found")).toHaveLength(2);
    expect(screen.getAllByText("Fix didn't resolve the failure")).toHaveLength(2);
  });

  it("only shows real, deduplicated errors — not info-level noise or repeated duplicates", () => {
    render(
      <IncidentPipelineStepper
        incident={{
          status: "validating",
          attempt_count: 0,
          evidence: {
            logs: [
              { message: "Server is listening at 8000", severity: "info" },
              { message: "Could not generate B2 download authorization for uploads feed", severity: "warn" },
              { message: "Could not generate B2 download authorization for uploads feed", severity: "warn" },
              { message: "Upload failed: Request failed with status code 401", severity: "error" },
              { message: "Upload failed: Request failed with status code 401", severity: "error" },
            ],
          },
        }}
      />
    );

    expect(screen.getByText("What went wrong")).toBeInTheDocument();
    expect(
      screen.getAllByText("Upload failed: Request failed with status code 401")
    ).toHaveLength(1);
    expect(screen.queryByText("Server is listening at 8000")).not.toBeInTheDocument();
    expect(
      screen.queryByText("Could not generate B2 download authorization for uploads feed")
    ).not.toBeInTheDocument();
  });

  it("shows nothing under 'What went wrong' when evidence has no real errors, only noise", () => {
    render(
      <IncidentPipelineStepper
        incident={{
          status: "validating",
          attempt_count: 0,
          evidence: {
            logs: [
              { message: "Server is listening at 8000", severity: "info" },
              { message: "No stuck jobs found. System is clean.", severity: "info" },
            ],
          },
        }}
      />
    );

    expect(screen.queryByText("What went wrong")).not.toBeInTheDocument();
  });

  it("does not render evidence/attempt sections when there is nothing to show", () => {
    render(<IncidentPipelineStepper incident={{ status: "escalated", attempt_count: 3 }} />);

    expect(screen.queryByText("What went wrong")).not.toBeInTheDocument();
    expect(screen.queryByText(/Suggested fix/)).not.toBeInTheDocument();
  });

  it("shows RCA evidence and the suggested fix while still in progress, not only once escalated", () => {
    render(
      <IncidentPipelineStepper
        incident={{
          status: "validating",
          attempt_count: 0,
          root_cause_summary: "Missing null check in the upload handler",
          evidence: {
            logs: [{ message: "TypeError: Cannot read properties of undefined", severity: "error" }],
          },
          fix_proposals: [
            {
              attempt_number: 1,
              diff: "--- a/routes/uploadRoute.js\n+++ b/routes/uploadRoute.js\n",
              validation_result: "pending",
              validation_notes: null,
            },
          ],
        }}
      />
    );

    expect(screen.getByText("Root cause")).toBeInTheDocument();
    expect(screen.getByText("Missing null check in the upload handler")).toBeInTheDocument();
    expect(screen.getByText("What went wrong")).toBeInTheDocument();
    expect(screen.getByText("Suggested fix")).toBeInTheDocument();
    expect(screen.getByText(/uploadRoute\.js/)).toBeInTheDocument();
  });

  it("shows the resolved incident as done, not as an active step", () => {
    render(<IncidentPipelineStepper incident={{ status: "resolved" }} />);

    expect(screen.getAllByText("Resolved").length).toBeGreaterThan(0);
    expect(screen.queryByText("In progress", { selector: "span" })).not.toBeInTheDocument();
    expect(screen.getAllByText("Done")).toHaveLength(INCIDENT_PIPELINE_STAGES.length);
  });
});
