import React from "react";
import { INCIDENT_PIPELINE_STAGES, describeIncidentPipeline } from "../lib/incidentPipeline";
import { IncidentStageIcons } from "../lib/incidentStageIcons";
import { CheckCircleIcon, AlertCircleIcon, AlertTriangleIcon, SpinnerIcon } from "./icons";

const nodeState = (index, currentIndex, isResolved) => {
  if (isResolved) return "complete";
  if (index < currentIndex) return "complete";
  if (index === currentIndex) return "active";
  return "upcoming";
};

const nodeStyles = {
  complete: "border-emerald-400/40 bg-emerald-500/15 text-emerald-300",
  active: "border-cyan-400/50 bg-cyan-500/15 text-cyan-200 shadow-[0_0_0_4px_rgba(34,211,238,0.12)]",
  upcoming: "border-white/10 bg-white/[0.03] text-slate-500",
};

const railStyles = {
  complete: "bg-emerald-400/40",
  active: "bg-gradient-to-b from-emerald-400/40 to-white/10",
  upcoming: "bg-white/10",
};

const VALIDATION_RESULT_LABELS = {
  passed: "Passed",
  pending: "Pending",
  failed_repro: "Fix didn't resolve the failure",
  failed_tests: "Full test suite failed",
  failed_coverage_reduction: "Reduced test coverage",
};

// Real evidence is a heterogeneous log entry shape (severity/service/trace
// vary by source) — fall back to the raw JSON rather than silently dropping
// a log that doesn't have a `message` field, since every entry here came
// straight from the backend (Constitution Principle III: never fabricate,
// but also never quietly hide real data).
const describeLogEntry = (log) => log.message || JSON.stringify(log);

// evidence.logs is the Log Agent's raw, unfiltered evidence window (up to
// 100 rows, every severity, straight from SigNoz) — useful for RCA, but
// "What went wrong" should only surface what actually went wrong: real
// errors, not info-level chatter ("Server is listening at 8000") or the
// same recurring warning logged once per request.
const getDisplayableErrorLogs = (logs) => {
  const seen = new Set();
  const errors = [];
  for (const log of logs) {
    if ((log.severity || "").toLowerCase() !== "error") continue;
    const description = describeLogEntry(log);
    if (seen.has(description)) continue;
    seen.add(description);
    errors.push(log);
  }
  return errors;
};

const RootCauseSummary = ({ incident }) => {
  if (!incident.root_cause_summary) return null;

  return (
    <div className="mt-4 rounded-lg border border-cyan-400/20 bg-cyan-500/10 px-3 py-2.5">
      <p className="text-[11px] font-semibold uppercase tracking-[0.15em] text-cyan-300/80">
        Root cause
      </p>
      <p className="mt-1 text-xs text-cyan-100">{incident.root_cause_summary}</p>
    </div>
  );
};

const EvidenceLogs = ({ evidence }) => {
  const logs = getDisplayableErrorLogs(evidence?.logs ?? []);
  if (logs.length === 0) return null;

  return (
    <div className="mt-4">
      <p className="text-[11px] font-semibold uppercase tracking-[0.15em] text-slate-400">
        What went wrong
      </p>
      <ul className="mt-1.5 space-y-1.5">
        {logs.map((log, index) => (
          <li
            key={index}
            className="rounded-lg border border-rose-400/20 bg-rose-500/5 px-2.5 py-1.5 text-xs text-rose-100"
          >
            {describeLogEntry(log)}
          </li>
        ))}
      </ul>
    </div>
  );
};

const AttemptHistory = ({ fixProposals }) => {
  if (!fixProposals || fixProposals.length === 0) return null;

  return (
    <div className="mt-4">
      <p className="text-[11px] font-semibold uppercase tracking-[0.15em] text-slate-400">
        Suggested fix{fixProposals.length > 1 ? " — attempt history" : ""}
      </p>
      <ol className="mt-1.5 space-y-2">
        {fixProposals.map((proposal) => {
          const passed = proposal.validation_result === "passed";
          const pending = proposal.validation_result === "pending";
          return (
            <li
              key={proposal.attempt_number}
              className="rounded-lg border border-white/10 bg-slate-950/60 p-2.5"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="text-xs font-medium text-white">
                  Attempt {proposal.attempt_number}
                </span>
                <span
                  className={`rounded-full px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider ${
                    passed
                      ? "bg-emerald-500/15 text-emerald-300"
                      : pending
                      ? "bg-cyan-500/15 text-cyan-200"
                      : "bg-rose-500/15 text-rose-300"
                  }`}
                >
                  {VALIDATION_RESULT_LABELS[proposal.validation_result] || proposal.validation_result}
                </span>
              </div>
              {proposal.diff && (
                <pre className="mt-1.5 max-h-40 overflow-auto whitespace-pre-wrap rounded-md bg-black/30 px-2 py-1.5 text-[11px] text-slate-300">
                  {proposal.diff}
                </pre>
              )}
              {proposal.validation_notes && (
                <p className="mt-1.5 text-xs text-rose-200">{proposal.validation_notes}</p>
              )}
            </li>
          );
        })}
      </ol>
    </div>
  );
};

/**
 * Incident-lifecycle variant of PipelineStepper: a vertical timeline of real
 * backend-recorded status checkpoints, driven only by the incident object
 * actually fetched from GET /incidents/:id — never a fabricated stage. RCA
 * findings and every fix attempt's diff are shown below the timeline
 * whenever the backend has recorded them, at any stage — not just once an
 * incident escalates.
 */
const IncidentPipelineStepper = ({ incident }) => {
  const { isEscalated, isResolved, currentIndex, stepLabel } = describeIncidentPipeline(incident);

  return (
    <div>
      {isEscalated ? (
        <div className="rounded-2xl border border-rose-400/30 bg-rose-500/10 p-4">
          <div className="flex items-center gap-2 text-rose-300">
            <AlertTriangleIcon className="h-5 w-5" />
            <p className="text-sm font-semibold">Escalated to on-call</p>
          </div>
          <p className="mt-1.5 text-xs text-rose-200">
            Automated remediation reached its {incident.attempt_count ?? 3}-attempt cap. A human
            needs to take it from here.
          </p>
        </div>
      ) : (
        <>
          <div className="flex items-center justify-between gap-3">
            <p className={`text-sm font-medium ${isResolved ? "text-emerald-300" : "text-cyan-200"}`}>
              {isResolved ? "Resolved" : "In progress"}
            </p>
            {!isResolved && <span className="text-xs uppercase tracking-[0.2em] text-slate-500">{stepLabel}</span>}
          </div>

          <ol className="mt-4 space-y-0">
            {INCIDENT_PIPELINE_STAGES.map((stage, index) => {
              const state = nodeState(index, currentIndex, isResolved);
              const Icon = state === "complete" ? CheckCircleIcon : IncidentStageIcons[stage.key] || AlertCircleIcon;
              const isLast = index === INCIDENT_PIPELINE_STAGES.length - 1;

              return (
                <li key={stage.key} className="relative flex gap-3 pb-5 last:pb-0">
                  {!isLast && (
                    <span
                      className={`absolute left-[15px] top-8 h-[calc(100%-1.5rem)] w-px ${railStyles[state]}`}
                      aria-hidden="true"
                    />
                  )}
                  <span
                    className={`relative flex h-8 w-8 shrink-0 items-center justify-center rounded-full border transition-colors duration-300 ${nodeStyles[state]}`}
                  >
                    {state === "active" ? <SpinnerIcon className="h-4 w-4" /> : <Icon className="h-4 w-4" />}
                  </span>
                  <div className="min-w-0 flex-1 pt-0.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <p className={`text-sm font-medium ${state === "upcoming" ? "text-slate-500" : "text-white"}`}>{stage.label}</p>
                      {state === "active" && (
                        <span className="rounded-full bg-cyan-500/15 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-cyan-200">
                          In progress
                        </span>
                      )}
                      {state === "complete" && (
                        <span className="rounded-full bg-emerald-500/15 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-emerald-300">
                          Done
                        </span>
                      )}
                    </div>
                    <p className="mt-0.5 text-xs text-slate-400">{stage.description}</p>
                  </div>
                </li>
              );
            })}
          </ol>
        </>
      )}

      <RootCauseSummary incident={incident} />
      <EvidenceLogs evidence={incident.evidence} />
      <AttemptHistory fixProposals={incident.fix_proposals} />
    </div>
  );
};

export default IncidentPipelineStepper;
