import React from "react";
import { PIPELINE_STAGES, describePipeline, formatRelativeTime } from "../lib/pipeline";
import { StageIcons } from "../lib/stageIcons";
import { CheckCircleIcon, AlertCircleIcon, SpinnerIcon } from "./icons";

const nodeState = (index, currentIndex, isFailed, isDone) => {
  if (isFailed && index === currentIndex) return "failed";
  // Once the job is ready, every step - including the final "Live" node -
  // is done. Nothing should still read as "in progress".
  if (isDone) return "complete";
  if (index < currentIndex) return "complete";
  if (index === currentIndex) return "active";
  return "upcoming";
};

const nodeStyles = {
  complete: "border-emerald-400/40 bg-emerald-500/15 text-emerald-300",
  active: "border-cyan-400/50 bg-cyan-500/15 text-cyan-200 shadow-[0_0_0_4px_rgba(34,211,238,0.12)]",
  upcoming: "border-white/10 bg-white/[0.03] text-slate-500",
  failed: "border-rose-400/50 bg-rose-500/15 text-rose-300",
};

const railStyles = {
  complete: "bg-emerald-400/40",
  active: "bg-gradient-to-b from-emerald-400/40 to-white/10",
  upcoming: "bg-white/10",
  failed: "bg-gradient-to-b from-emerald-400/40 to-rose-400/40",
};

/**
 * Renders honest pipeline status: a vertical timeline of real backend
 * checkpoints with the current step highlighted, instead of a fabricated
 * percentage bar.
 */
const PipelineStepper = ({ video, variant = "full" }) => {
  const { isFailed, isDone, currentIndex, stepLabel } = describePipeline(video);

  if (variant === "compact") {
    return (
      <div className="flex items-center gap-1.5">
        {PIPELINE_STAGES.map((stage, index) => {
          const state = nodeState(index, currentIndex, isFailed, isDone);
          return (
            <span
              key={stage.key}
              title={stage.label}
              className={`h-1.5 flex-1 rounded-full transition-colors duration-300 ${
                state === "complete"
                  ? "bg-emerald-400"
                  : state === "active"
                  ? "bg-cyan-400 animate-pulse"
                  : state === "failed"
                  ? "bg-rose-400"
                  : "bg-white/10"
              }`}
            />
          );
        })}
      </div>
    );
  }

  return (
    <div>
      <div className="flex items-center justify-between gap-3">
        <p className={`text-sm font-medium ${isFailed ? "text-rose-300" : isDone ? "text-emerald-300" : "text-cyan-200"}`}>
          {isFailed ? "Pipeline failed" : isDone ? "Live and ready" : "In progress"}
        </p>
        {!isDone && <span className="text-xs uppercase tracking-[0.2em] text-slate-500">{stepLabel}</span>}
      </div>

      <ol className="mt-4 space-y-0">
        {PIPELINE_STAGES.map((stage, index) => {
          const state = nodeState(index, currentIndex, isFailed, isDone);
          const Icon = state === "failed" ? AlertCircleIcon : state === "complete" ? CheckCircleIcon : StageIcons[stage.key];
          const isLast = index === PIPELINE_STAGES.length - 1;

          return (
            <li key={stage.key} className="relative flex gap-3 pb-5 last:pb-0">
              {!isLast && (
                <span
                  className={`absolute left-[15px] top-8 h-[calc(100%-1.5rem)] w-px ${railStyles[state === "failed" ? "failed" : state]}`}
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
                  {state === "failed" && (
                    <span className="rounded-full bg-rose-500/15 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-rose-300">
                      Failed here
                    </span>
                  )}
                </div>
                <p className="mt-0.5 text-xs text-slate-400">{stage.description}</p>
                {state === "failed" && video.error_message && (
                  <p className="mt-1.5 rounded-lg border border-rose-400/20 bg-rose-500/10 px-2.5 py-1.5 text-xs text-rose-200">
                    {video.error_message}
                  </p>
                )}
                {state === "active" && video.updated_at && (
                  <p className="mt-0.5 text-[11px] text-slate-500">Started {formatRelativeTime(video.updated_at)}</p>
                )}
              </div>
            </li>
          );
        })}
      </ol>
    </div>
  );
};

export default PipelineStepper;
