import React from "react";
import {
  AlertTriangleIcon,
  GitPullRequestIcon,
  LibraryIcon,
  PipelineIcon,
  UploadCloudIcon,
} from "../components/icons";
import { useUploads } from "../context/useUploads";

const NAV_ITEMS = [
  { key: "library", label: "Library", description: "Browse ready assets", icon: LibraryIcon },
  { key: "uploads", label: "Uploads", description: "Live pipeline status", icon: UploadCloudIcon },
  {
    key: "incidents",
    label: "Incidents",
    description: "Autonomous RCA & fixes",
    icon: AlertTriangleIcon,
  },
  {
    key: "pull-requests",
    label: "Pull Requests",
    description: "Review & approve fixes",
    icon: GitPullRequestIcon,
  },
  {
    key: "pipeline",
    label: "Pipeline",
    description: "Live build & deploy",
    icon: PipelineIcon,
  },
];

const Sidebar = ({ route, onNavigate }) => {
  const { activeCount } = useUploads();

  return (
    <aside className="flex h-full w-full flex-col border-r border-white/10 bg-slate-950/80 px-3 py-5">
      <div className="flex items-center gap-2.5 px-2">
        <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-cyan-400 to-indigo-500 shadow-lg shadow-cyan-500/20">
          <svg viewBox="0 0 24 24" className="h-5 w-5 fill-slate-950" aria-hidden="true">
            <path d="M4 5.5A1.5 1.5 0 0 1 5.5 4h4A1.5 1.5 0 0 1 11 5.5v4A1.5 1.5 0 0 1 9.5 11h-4A1.5 1.5 0 0 1 4 9.5v-4Zm9 9A1.5 1.5 0 0 1 14.5 13h4a1.5 1.5 0 0 1 1.5 1.5v4a1.5 1.5 0 0 1-1.5 1.5h-4A1.5 1.5 0 0 1 13 18.5v-4Zm-9 .5a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v4a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1v-4ZM14 5.5A1.5 1.5 0 0 1 15.5 4h4A1.5 1.5 0 0 1 21 5.5v4A1.5 1.5 0 0 1 19.5 11h-4A1.5 1.5 0 0 1 14 9.5v-4Z" />
          </svg>
        </div>
        <div className="min-w-0">
          <p className="truncate text-sm font-semibold text-white">Vodline</p>
          <p className="truncate text-[11px] uppercase tracking-[0.18em] text-slate-500">Media Console</p>
        </div>
      </div>

      <nav className="mt-8 flex flex-1 flex-col gap-1">
        {NAV_ITEMS.map((item) => {
          const isActive = route === item.key;
          const Icon = item.icon;
          return (
            <button
              key={item.key}
              type="button"
              onClick={() => onNavigate(item.key)}
              className={`group flex items-center gap-3 rounded-xl px-3 py-2.5 text-left transition-colors ${
                isActive ? "bg-white/[0.08] text-white" : "text-slate-400 hover:bg-white/[0.04] hover:text-slate-200"
              }`}
            >
              <span
                className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border transition-colors ${
                  isActive ? "border-cyan-400/30 bg-cyan-500/15 text-cyan-200" : "border-white/10 bg-white/[0.02] text-slate-400 group-hover:text-slate-200"
                }`}
              >
                <Icon className="h-[18px] w-[18px]" />
              </span>
              <span className="min-w-0 flex-1">
                <span className="flex items-center gap-2">
                  <span className="text-sm font-medium">{item.label}</span>
                  {item.key === "uploads" && activeCount > 0 && (
                    <span className="rounded-full bg-cyan-500/20 px-1.5 py-0.5 text-[10px] font-semibold leading-none text-cyan-200">
                      {activeCount}
                    </span>
                  )}
                </span>
                <span className="block truncate text-xs text-slate-500">{item.description}</span>
              </span>
            </button>
          );
        })}
      </nav>

      <div className="rounded-xl border border-white/10 bg-white/[0.02] px-3 py-3">
        <p className="text-[11px] uppercase tracking-[0.18em] text-slate-500">Status</p>
        <div className="mt-1.5 flex items-center gap-2">
          <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" />
          <p className="text-xs text-slate-300">All systems operational</p>
        </div>
      </div>
    </aside>
  );
};

export default Sidebar;
