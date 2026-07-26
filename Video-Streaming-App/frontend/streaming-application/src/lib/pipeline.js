// Canonical pipeline stages, mirroring the backend's `videos.status` values.
// The transcoder-lambda (AWS Lambda, replacing the old GitHub Actions
// workflow) and the upload/worker backend code report real checkpoints as
// the job moves through this list — nothing here is fabricated
// client-side, which is why we show "current step" instead of a fake percentage.
export const PIPELINE_STAGES = [
  {
    key: "pending",
    label: "Upload received",
    shortLabel: "Received",
    description: "Metadata recorded and the raw file is transferring into secure storage.",
  },
  {
    key: "queued",
    label: "Queued for processing",
    shortLabel: "Queued",
    description: "Raw file stored. Waiting for a transcoding worker to pick up the job.",
  },
  {
    key: "dispatched",
    label: "Dispatching worker",
    shortLabel: "Dispatch",
    description: "Job handed off to the transcoding pipeline.",
  },
  {
    key: "downloading",
    label: "Fetching source",
    shortLabel: "Fetch",
    description: "Pipeline worker is pulling the raw asset for processing.",
  },
  {
    key: "transcoding",
    label: "Transcoding",
    shortLabel: "Encode",
    description: "Encoding adaptive bitrate renditions — 1080p, 720p and 480p.",
  },
  {
    key: "uploading_output",
    label: "Publishing streams",
    shortLabel: "Publish",
    description: "Uploading HLS manifests and segments to delivery storage.",
  },
  {
    key: "finalizing",
    label: "Finalizing",
    shortLabel: "Finalize",
    description: "Cleaning up temporary assets and closing out the job.",
  },
  {
    key: "ready",
    label: "Live",
    shortLabel: "Live",
    description: "Adaptive playback is available in the library.",
  },
];

export const TERMINAL_STATUSES = ["ready", "failed"];

export const isActiveUpload = (video) => !TERMINAL_STATUSES.includes(video.status);

export const stageIndexOf = (stageKey) => {
  const index = PIPELINE_STAGES.findIndex((stage) => stage.key === stageKey);
  return index === -1 ? 0 : index;
};

// Derives an honest progress summary for a video's pipeline job. There is no
// byte-accurate percentage available for backend stages (ffmpeg doesn't report
// one back to us), so this exposes step position rather than a fake percentage.
export const describePipeline = (video) => {
  const isFailed = video.status === "failed";
  const positionKey = isFailed ? video.last_stage || "pending" : video.status;
  const currentIndex = stageIndexOf(positionKey);
  const total = PIPELINE_STAGES.length;

  return {
    isFailed,
    isDone: video.status === "ready",
    currentIndex,
    total,
    currentStage: PIPELINE_STAGES[currentIndex],
    stepLabel: `Step ${currentIndex + 1} of ${total}`,
  };
};

export const formatRelativeTime = (isoString) => {
  if (!isoString) return "";
  const date = new Date(isoString);
  const diffMs = Date.now() - date.getTime();
  const diffSec = Math.max(0, Math.round(diffMs / 1000));

  if (diffSec < 5) return "just now";
  if (diffSec < 60) return `${diffSec}s ago`;
  const diffMin = Math.round(diffSec / 60);
  if (diffMin < 60) return `${diffMin}m ago`;
  const diffHour = Math.round(diffMin / 60);
  if (diffHour < 24) return `${diffHour}h ago`;
  const diffDay = Math.round(diffHour / 24);
  return `${diffDay}d ago`;
};
