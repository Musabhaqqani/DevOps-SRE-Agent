import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import PipelineStageTracker from "../components/PipelineStageTracker";

const STAGES = [
  { name: "checkout", label: "Checkout code", status: "succeeded" },
  { name: "install_dependencies", label: "Install dependencies", status: "succeeded" },
  { name: "run_tests", label: "Run tests", status: "running" },
  { name: "deploy_to_dev", label: "Deploy to dev", status: "pending" },
];

describe("PipelineStageTracker", () => {
  it("renders every real stage, with its own real status — never a fabricated one", () => {
    render(<PipelineStageTracker stages={STAGES} />);

    STAGES.forEach((stage) => {
      expect(screen.getByText(stage.label)).toBeInTheDocument();
    });
    expect(screen.getAllByText("Passed")).toHaveLength(2);
    expect(screen.getByText("Running")).toBeInTheDocument();
    expect(screen.getByText("Pending")).toBeInTheDocument();
  });

  it("shows a failed stage as failed, not silently as pending or running", () => {
    render(
      <PipelineStageTracker
        stages={[{ name: "run_tests", label: "Run tests", status: "failed" }]}
      />
    );

    expect(screen.getByText("Failed")).toBeInTheDocument();
    expect(screen.queryByText("Pending")).not.toBeInTheDocument();
    expect(screen.queryByText("Running")).not.toBeInTheDocument();
  });

  it("shows an honest empty state instead of fabricating a pipeline that hasn't run", () => {
    render(<PipelineStageTracker stages={[]} />);

    expect(screen.getByText("No pipeline run yet.")).toBeInTheDocument();
  });

  it("handles a missing stages prop the same as empty, without crashing", () => {
    render(<PipelineStageTracker />);

    expect(screen.getByText("No pipeline run yet.")).toBeInTheDocument();
  });
});
