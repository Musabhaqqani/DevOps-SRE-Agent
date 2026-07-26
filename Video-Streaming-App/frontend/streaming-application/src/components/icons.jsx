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

// GitHub-style PR status glyphs (filled, not outline, matching octicons'
// pull-request/merged/closed marks) so PR list rows read at a glance.
export const PullRequestOpenIcon = (props) => (
  <svg viewBox="0 0 16 16" fill="currentColor" aria-hidden {...props}>
    <path d="M1.5 3.25a2.25 2.25 0 1 1 3 2.122v5.256a2.251 2.251 0 1 1-1.5 0V5.372A2.25 2.25 0 0 1 1.5 3.25Zm5.677 -0.177 2.146 2.146a0.25 0.25 0 0 1 0 0.354l-2.146 2.146A0.25 0.25 0 0 1 6.75 7.543V6h-0.25a1 1 0 0 0-1 1v0.5H4V7A2.5 2.5 0 0 1 6.5 4.5h0.25V2.957a0.25 0.25 0 0 1 0.427 -0.177ZM10.5 12.25a0.75 0.75 0 1 0 1.5 0 0.75 0.75 0 0 0 -1.5 0Zm0.75 -8.25a2.25 2.25 0 1 0 -1 4.146V8h-0.5v1.5h0.5v0.878a2.25 2.25 0 1 0 1.5 0V9.5h0.5V8h-0.5V6.146A2.25 2.25 0 0 0 11.25 4Zm0 -0.75a0.75 0.75 0 1 1 0 1.5 0.75 0.75 0 0 1 0 -1.5ZM2.75 4a0.75 0.75 0 1 1 0 -1.5 0.75 0.75 0 0 1 0 1.5Zm0 8.75a0.75 0.75 0 1 1 0 -1.5 0.75 0.75 0 0 1 0 1.5Z" />
  </svg>
);

export const PullRequestMergedIcon = (props) => (
  <svg viewBox="0 0 16 16" fill="currentColor" aria-hidden {...props}>
    <path d="M5.45 5.154A4.25 4.25 0 0 0 9.25 7.5h1.378a2.251 2.251 0 1 1 0 1.5H9.25A5.734 5.734 0 0 1 5 7.123v3.505a2.25 2.25 0 1 1 -1.5 0V5.372a2.25 2.25 0 1 1 1.95 -0.218ZM4.25 13.5a0.75 0.75 0 1 0 0 -1.5 0.75 0.75 0 0 0 0 1.5Zm8.5 -4.5a0.75 0.75 0 1 0 0 -1.5 0.75 0.75 0 0 0 0 1.5ZM5 3.25a0.75 0.75 0 1 0 -1.5 0 0.75 0.75 0 0 0 1.5 0Z" />
  </svg>
);

export const PullRequestClosedIcon = (props) => (
  <svg viewBox="0 0 16 16" fill="currentColor" aria-hidden {...props}>
    <path d="M3.25 1a2.25 2.25 0 0 1 0.75 4.372v5.256a2.251 2.251 0 1 1 -1.5 0V5.372A2.25 2.25 0 0 1 3.25 1Zm9.5 5.372a2.25 2.25 0 1 0 -1.5 0v1.836A1.75 1.75 0 0 1 9.5 9.958H8.81l0.72 -0.72a0.75 0.75 0 0 0 -1.06 -1.06L6.72 9.928a0.75 0.75 0 0 0 0 1.06l1.75 1.75a0.75 0.75 0 1 0 1.06 -1.06l-0.72 -0.72h0.69a3.25 3.25 0 0 0 3.25 -3.25V6.372ZM4 3.25a0.75 0.75 0 1 1 -1.5 0 0.75 0.75 0 0 1 1.5 0ZM3.25 13.5a0.75 0.75 0 1 0 0 -1.5 0.75 0.75 0 0 0 0 1.5Zm8.5 -8.25a0.75 0.75 0 1 0 0 -1.5 0.75 0.75 0 0 0 0 1.5Z" />
  </svg>
);

export const ZapIcon = (props) => (
  <svg {...base(props)}>
    <path d="M12.5 3 5 13.5h5.5L11 21l7.5-10.5H13L12.5 3Z" />
  </svg>
);

export const HelpCircleIcon = (props) => (
  <svg {...base(props)}>
    <circle cx="12" cy="12" r="9" />
    <path d="M9.3 9.2a2.7 2.7 0 1 1 4.2 2.25c-.85.58-1.5 1.1-1.5 2.05" />
    <path d="M12 17h.01" />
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
