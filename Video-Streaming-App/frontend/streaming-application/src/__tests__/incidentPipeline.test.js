import { describe, expect, it } from "vitest";
import {
  INCIDENT_PIPELINE_STAGES,
  describeIncidentPipeline,
  isActiveIncident,
  stageIndexOf,
} from "../lib/incidentPipeline";

describe("incidentPipeline", () => {
  it("maps every known status to its own stage index", () => {
    INCIDENT_PIPELINE_STAGES.forEach((stage, index) => {
      expect(stageIndexOf(stage.key)).toBe(index);
    });
  });

  it("falls back to index 0 for an unknown status", () => {
    expect(stageIndexOf("not-a-real-status")).toBe(0);
  });

  it("treats resolved and escalated incidents as inactive", () => {
    expect(isActiveIncident({ status: "resolved" })).toBe(false);
    expect(isActiveIncident({ status: "escalated" })).toBe(false);
  });

  it("treats every non-terminal status as active", () => {
    INCIDENT_PIPELINE_STAGES.forEach((stage) => {
      if (stage.key === "resolved") return;
      expect(isActiveIncident({ status: stage.key })).toBe(true);
    });
  });

  it("describes an escalated incident without fabricating a stage position", () => {
    const summary = describeIncidentPipeline({ status: "escalated" });
    expect(summary.isEscalated).toBe(true);
    expect(summary.currentStage).toBeNull();
    expect(summary.stepLabel).toBe("Escalated");
  });

  it("describes an in-progress incident's real stage", () => {
    const summary = describeIncidentPipeline({ status: "validating" });
    expect(summary.isEscalated).toBe(false);
    expect(summary.currentStage.key).toBe("validating");
    expect(summary.stepLabel).toBe(`Step ${summary.currentIndex + 1} of ${summary.total}`);
  });

  it("marks a resolved incident as done", () => {
    const summary = describeIncidentPipeline({ status: "resolved" });
    expect(summary.isResolved).toBe(true);
    expect(summary.currentStage.key).toBe("resolved");
  });
});
