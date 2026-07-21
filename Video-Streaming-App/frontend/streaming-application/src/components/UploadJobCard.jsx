import React, { useState } from "react";
import PipelineStepper from "./PipelineStepper";
import { describePipeline, formatRelativeTime, isActiveUpload } from "../lib/pipeline";
import { ChevronRightIcon, CheckCircleIcon, AlertCircleIcon, SpinnerIcon } from "./icons";

const STATUS_PILL = {
  ready: "border-emerald-400/30 bg-emerald-500/10 text-emerald-300",
  failed: "border-rose-400/30 bg-rose-500/10 text-rose-300",
  active: "border-cyan-400/30 bg-cyan-500/10 text-cyan-200",
};

const UploadJobCard = ({ video }) => {
  const isActive = isActiveUpload(video);
  const [isExpanded, setIsExpanded] = useState(isActive);
  const { currentStage, isFailed, isDone, stepLabel } = describePipeline(video);

  const pillClass = isFailed ? STATUS_PILL.failed : isDone ? STATUS_PILL.ready : STATUS_PILL.active;
  const pillLabel = isFailed ? "Failed" : isDone ? "Live" : currentStage.shortLabel;
  const PillIcon = isFailed ? AlertCircleIcon : isDone ? CheckCircleIcon : SpinnerIcon;

  return (
    <div
      className={`overflow-hidden rounded-2xl border bg-slate-950/70 transition-colors ${
        isFailed ? "border-rose-400/20" : isActive ? "border-cyan-400/20" : "border-white/10"
      }`}
    >
      <button
        type="button"
        onClick={() => setIsExpanded((prev) => !prev)}
        className="flex w-full items-center gap-3 px-4 py-3.5 text-left"
      >
        <span className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-full border ${pillClass}`}>
          <PillIcon className={`h-4 w-4 ${!isDone && !isFailed ? "animate-spin" : ""}`} />
        </span>

        <div className="min-w-0 flex-1">
          <p className="truncate text-sm font-medium text-white">{video.title || video.original_file_name || `Video #${video.id}`}</p>
          <p className="truncate text-xs text-slate-500">{video.original_file_name}</p>
        </div>

        <div className="hidden shrink-0 flex-col items-end gap-0.5 sm:flex">
          <span className={`rounded-full border px-2.5 py-0.5 text-[11px] font-semibold uppercase tracking-wider ${pillClass}`}>
            {pillLabel}
          </span>
          <span className="text-[11px] text-slate-500">
            {isDone ? `Ready ${formatRelativeTime(video.updated_at)}` : `Updated ${formatRelativeTime(video.updated_at)}`}
          </span>
        </div>

        {!isDone && !isFailed && (
          <span className="hidden shrink-0 text-xs text-slate-500 md:inline">{stepLabel}</span>
        )}

        <ChevronRightIcon className={`h-4 w-4 shrink-0 text-slate-500 transition-transform ${isExpanded ? "rotate-90" : ""}`} />
      </button>

      {isExpanded && (
        <div className="border-t border-white/10 px-4 py-4 sm:px-5">
          <PipelineStepper video={video} />
        </div>
      )}
    </div>
  );
};

export default UploadJobCard;
