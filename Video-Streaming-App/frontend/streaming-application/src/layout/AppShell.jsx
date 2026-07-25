import React, { useState } from "react";
import Sidebar from "./Sidebar";
import { UploadCloudIcon, HelpCircleIcon } from "../components/icons";

const PAGE_META = {
  library: { title: "Media library", subtitle: "Browse and play ready assets" },
  uploads: { title: "Uploads", subtitle: "Live status for every pipeline job" },
  incidents: { title: "Incidents", subtitle: "Autonomous RCA and fix pipeline" },
  "pull-requests": { title: "Pull Requests", subtitle: "Review and approve agent-proposed fixes" },
};

const AppShell = ({ route, onNavigate, onReplayTour, children }) => {
  const [isMobileNavOpen, setIsMobileNavOpen] = useState(false);
  const meta = PAGE_META[route] || PAGE_META.library;

  const navigate = (next) => {
    onNavigate(next);
    setIsMobileNavOpen(false);
  };

  return (
    <div className="flex min-h-screen bg-slate-950 text-slate-100">
      <div className="hidden w-64 shrink-0 lg:block">
        <div className="fixed h-screen w-64">
          <Sidebar route={route} onNavigate={navigate} />
        </div>
      </div>

      {isMobileNavOpen && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <button
            type="button"
            aria-label="Close navigation"
            className="absolute inset-0 bg-slate-950/70 backdrop-blur-sm"
            onClick={() => setIsMobileNavOpen(false)}
          />
          <div className="relative h-full w-64">
            <Sidebar route={route} onNavigate={navigate} />
          </div>
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex items-center gap-3 border-b border-white/10 bg-slate-950/85 px-4 py-3 backdrop-blur sm:px-6 lg:px-8">
          <button
            type="button"
            onClick={() => setIsMobileNavOpen(true)}
            className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-white/10 text-slate-300 lg:hidden"
            aria-label="Open navigation"
          >
            <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round">
              <path d="M4 6h16M4 12h16M4 18h16" />
            </svg>
          </button>

          <div className="min-w-0 flex-1">
            <h1 className="truncate text-lg font-semibold text-white">{meta.title}</h1>
            <p className="truncate text-xs text-slate-500">{meta.subtitle}</p>
          </div>

          {onReplayTour && (
            <button
              type="button"
              onClick={onReplayTour}
              aria-label="Replay walkthrough"
              title="Replay walkthrough"
              className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full border border-white/10 text-slate-400 transition hover:border-white/20 hover:text-slate-200"
            >
              <HelpCircleIcon className="h-4.5 w-4.5" />
            </button>
          )}

          <button
            type="button"
            data-tour="new-upload-button"
            onClick={() => navigate("uploads")}
            className="flex items-center gap-2 rounded-full border border-cyan-400/30 bg-cyan-500/10 px-3.5 py-2 text-sm font-medium text-cyan-200 transition hover:bg-cyan-500/20"
          >
            <UploadCloudIcon className="h-4 w-4" />
            <span className="hidden sm:inline">New upload</span>
          </button>
        </header>

        <main className="flex-1 px-4 py-6 sm:px-6 lg:px-8">{children}</main>
      </div>
    </div>
  );
};

export default AppShell;
