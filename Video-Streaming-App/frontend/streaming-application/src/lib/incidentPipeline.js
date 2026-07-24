// Canonical incident lifecycle stages, mirroring the backend's `Incident.status`
// values (data-model.md). The RCA/Fixer/Reviewer/WatchDog agents report real
// checkpoints as the incident moves through this list — nothing here is
// fabricated client-side, matching the honest-status pattern in lib/pipeline.js.
export const INCIDENT_PIPELINE_STAGES = [
  {
    key: "received",
    label: "Alert received",
    shortLabel: "Received",
    description: "A qualifying SigNoz alert was recorded and an incident was opened.",
  },
  {
    key: "analyzing",
    label: "Root cause analysis",
    shortLabel: "Analyzing",
    description:
      "Log, Context and Dependency agents are gathering evidence for a root cause hypothesis.",
  },
  {
    key: "fix_proposed",
    label: "Fix proposed",
    shortLabel: "Fix proposed",
    description: "A candidate code change has been produced and is queued for sandbox validation.",
  },
  {
    key: "validating",
    label: "Validating in sandbox",
    shortLabel: "Validating",
    description: "The proposed fix is being applied and tested in an isolated sandbox.",
  },
  {
    key: "pr_raised",
    label: "Pull request opened",
    shortLabel: "PR raised",
    description: "A validated fix has been raised as a pull request.",
  },
  {
    key: "reviewed",
    label: "Reviewed",
    shortLabel: "Reviewed",
    description:
      "A human approved and merged the fix (or requested changes) on the Pull Requests tab — deploying is a separate decision, made next.",
  },
  {
    key: "deploying",
    label: "Deploying to dev",
    shortLabel: "Deploying",
    description: "A human triggered a build; the merged fix is being deployed to the dev environment.",
  },
  {
    key: "resolved",
    label: "Resolved",
    shortLabel: "Resolved",
    description: "The deployment succeeded and the incident is closed.",
  },
];

// `escalated` is reachable from either `validating` or `reviewed` once the
// 3-attempt cap is exhausted (data-model.md) — it isn't a position on the
// linear stage list above, so it's tracked separately rather than forced
// onto the stepper.
export const ESCALATED_STATUS = "escalated";

export const TERMINAL_STATUSES = ["resolved", "escalated"];

export const isActiveIncident = (incident) => !TERMINAL_STATUSES.includes(incident.status);

export const stageIndexOf = (statusKey) => {
  const index = INCIDENT_PIPELINE_STAGES.findIndex((stage) => stage.key === statusKey);
  return index === -1 ? 0 : index;
};

// Derives an honest progress summary for an incident's lifecycle — step
// position, not a fabricated percentage, same rationale as describePipeline
// in lib/pipeline.js.
export const describeIncidentPipeline = (incident) => {
  const isEscalated = incident.status === ESCALATED_STATUS;
  const currentIndex = stageIndexOf(incident.status);
  const total = INCIDENT_PIPELINE_STAGES.length;

  return {
    isEscalated,
    isResolved: incident.status === "resolved",
    currentIndex,
    total,
    currentStage: isEscalated ? null : INCIDENT_PIPELINE_STAGES[currentIndex],
    stepLabel: isEscalated ? "Escalated" : `Step ${currentIndex + 1} of ${total}`,
  };
};
