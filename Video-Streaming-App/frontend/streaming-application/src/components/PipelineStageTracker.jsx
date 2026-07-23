import React from "react";
import { CheckCircleIcon, AlertCircleIcon, ClockIcon, SpinnerIcon } from "./icons";

const NODE_STYLES = {
  pending: "border-white/10 bg-white/[0.03] text-slate-500",
  running: "border-cyan-400/50 bg-cyan-500/15 text-cyan-200 shadow-[0_0_0_4px_rgba(34,211,238,0.12)]",
  succeeded: "border-emerald-400/40 bg-emerald-500/15 text-emerald-300",
  failed: "border-rose-400/50 bg-rose-500/15 text-rose-300",
};

const CONNECTOR_STYLES = {
  pending: "bg-white/10",
  running: "bg-gradient-to-r from-emerald-400/40 to-white/10",
  succeeded: "bg-emerald-400/40",
  failed: "bg-gradient-to-r from-emerald-400/40 to-rose-400/40",
};

const STATUS_LABELS = {
  pending: "Pending",
  running: "Running",
  succeeded: "Passed",
  failed: "Failed",
};

/**
 * Horizontal CI/CD-style build tracker (CloudBees/Jenkins-flavored), driven
 * only by the real `pipeline_stages` array persisted on a Deployment —
 * never a fabricated progress bar (Constitution Principle III). Every
 * status shown here traces back to a real stage transition
 * DevOpsPipelineSimulator committed to the backend.
 */
const PipelineStageTracker = ({ stages }) => {
  if (!stages || stages.length === 0) {
    return <p className="text-xs text-slate-500">No pipeline run yet.</p>;
  }

  return (
    <div className="flex items-start overflow-x-auto pb-1">
      {stages.map((stage, index) => {
        const status = stage.status || "pending";
        const isLast = index === stages.length - 1;
        const Icon =
          status === "succeeded" ? CheckCircleIcon : status === "failed" ? AlertCircleIcon : ClockIcon;

        return (
          <div key={stage.name} className="flex items-start">
            <div className="flex w-28 shrink-0 flex-col items-center text-center">
              <span
                className={`flex h-9 w-9 items-center justify-center rounded-full border transition-colors duration-300 ${NODE_STYLES[status] || NODE_STYLES.pending}`}
              >
                {status === "running" ? <SpinnerIcon className="h-4 w-4" /> : <Icon className="h-4 w-4" />}
              </span>
              <span className="mt-1.5 text-[11px] font-medium text-slate-200">{stage.label}</span>
              <span className="text-[10px] uppercase tracking-wider text-slate-500">
                {STATUS_LABELS[status] || status}
              </span>
            </div>
            {!isLast && (
              <span
                className={`mt-[17px] h-px w-6 shrink-0 ${CONNECTOR_STYLES[status] || CONNECTOR_STYLES.pending}`}
                aria-hidden="true"
              />
            )}
          </div>
        );
      })}
    </div>
  );
};

export default PipelineStageTracker;
