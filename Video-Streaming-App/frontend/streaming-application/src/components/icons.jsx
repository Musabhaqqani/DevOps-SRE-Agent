import React from "react";

const base = (props) => ({
  viewBox: "0 0 24 24",
  fill: "none",
  stroke: "currentColor",
  strokeWidth: 1.8,
  strokeLinecap: "round",
  strokeLinejoin: "round",
  "aria-hidden": true,
  ...props,
});

export const LibraryIcon = (props) => (
  <svg {...base(props)}>
    <rect x="3" y="4" width="7" height="16" rx="1.5" />
    <rect x="14" y="4" width="7" height="10" rx="1.5" />
    <path d="M14 18h7" />
  </svg>
);

export const UploadCloudIcon = (props) => (
  <svg {...base(props)}>
    <path d="M7 18a4.5 4.5 0 0 1-.6-8.96A5.5 5.5 0 0 1 17.4 8.05 4 4 0 0 1 17 16" />
    <path d="M12 12v7" />
    <path d="M9.5 14.5 12 12l2.5 2.5" />
  </svg>
);

export const CheckCircleIcon = (props) => (
  <svg {...base(props)}>
    <circle cx="12" cy="12" r="9" />
    <path d="m8.5 12.5 2.5 2.5 4.5-5" />
  </svg>
);

export const AlertCircleIcon = (props) => (
  <svg {...base(props)}>
    <circle cx="12" cy="12" r="9" />
    <path d="M12 8v5" />
    <path d="M12 16h.01" />
  </svg>
);

export const ClockIcon = (props) => (
  <svg {...base(props)}>
    <circle cx="12" cy="12" r="9" />
    <path d="M12 7v5l3.2 2" />
  </svg>
);

export const SendIcon = (props) => (
  <svg {...base(props)}>
    <path d="m4 12 16-8-6.5 16-3-6.5L4 12Z" />
  </svg>
);

export const DownloadIcon = (props) => (
  <svg {...base(props)}>
    <path d="M12 4v11" />
    <path d="m7 10.5 5 4.5 5-4.5" />
    <path d="M5 19h14" />
  </svg>
);

export const CpuIcon = (props) => (
  <svg {...base(props)}>
    <rect x="6" y="6" width="12" height="12" rx="1.5" />
    <rect x="9.5" y="9.5" width="5" height="5" rx="0.5" />
    <path d="M9 2v2M15 2v2M9 20v2M15 20v2M2 9h2M2 15h2M20 9h2M20 15h2" />
  </svg>
);

export const BroomIcon = (props) => (
  <svg {...base(props)}>
    <path d="M19 5 10 14" />
    <path d="M7 17c-1.5 1.5-2 3-2 3s1.5-.5 3-2" />
    <path d="M10 14 4 16l3-6 3 4Z" />
    <path d="m14 10 5-5 2 2-5 5" />
  </svg>
);

export const PlayCircleIcon = (props) => (
  <svg {...base(props)}>
    <circle cx="12" cy="12" r="9" />
    <path d="M10.5 9.2v5.6l4.7-2.8-4.7-2.8Z" fill="currentColor" stroke="none" />
  </svg>
);

export const ChevronRightIcon = (props) => (
  <svg {...base(props)}>
    <path d="m9 6 6 6-6 6" />
  </svg>
);

export const FilmIcon = (props) => (
  <svg {...base(props)}>
    <rect x="3" y="4" width="18" height="16" rx="2" />
    <path d="M7 4v16M17 4v16M3 9h4M3 15h4M17 9h4M17 15h4" />
  </svg>
);

export const SpinnerIcon = (props) => (
  <svg {...base(props)} className={`animate-spin ${props.className || ""}`}>
    <path d="M12 3a9 9 0 1 0 9 9" />
  </svg>
);

export const AlertTriangleIcon = (props) => (
  <svg {...base(props)}>
    <path d="M12 3.5 21 19H3L12 3.5Z" />
    <path d="M12 10v4" />
    <path d="M12 16.5h.01" />
  </svg>
);

export const GitPullRequestIcon = (props) => (
  <svg {...base(props)}>
    <circle cx="6" cy="6" r="2.2" />
    <circle cx="6" cy="18" r="2.2" />
    <circle cx="18" cy="6" r="2.2" />
    <path d="M6 8.2V15.8" />
    <path d="M18 8.2v4.3a3 3 0 0 1-3 3h-3.5" />
  </svg>
);

export const PipelineIcon = (props) => (
  <svg {...base(props)}>
    <rect x="2.5" y="10" width="4.5" height="4.5" rx="1" />
    <rect x="9.75" y="10" width="4.5" height="4.5" rx="1" />
    <rect x="17" y="10" width="4.5" height="4.5" rx="1" />
    <path d="M7 12.25h2.75M14.25 12.25H17" />
  </svg>
);
