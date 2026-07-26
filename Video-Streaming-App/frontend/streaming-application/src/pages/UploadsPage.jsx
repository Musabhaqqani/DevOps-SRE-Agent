import React from "react";
import Upload from "../components/Upload";
import UploadJobCard from "../components/UploadJobCard";
import { useUploads } from "../context/useUploads";
import { isActiveUpload } from "../lib/pipeline";
import { UploadCloudIcon } from "../components/icons";

const UploadsPage = () => {
  const { uploads, isLoading, error, refresh, activeCount } = useUploads();

  const sortedUploads = [...uploads].sort((a, b) => {
    const aActive = isActiveUpload(a);
    const bActive = isActiveUpload(b);
    if (aActive !== bActive) return aActive ? -1 : 1;
    return new Date(b.created_at) - new Date(a.created_at);
  });

  return (
    <div className="flex flex-col gap-6">
      <Upload onUploadComplete={() => refresh()} />

      <section
        data-tour="uploads-list"
        className="rounded-[28px] border border-white/10 bg-slate-900/70 p-6 shadow-xl shadow-slate-950/20"
      >
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <p className="text-sm uppercase tracking-[0.3em] text-slate-400">Pipeline</p>
            <h2 className="mt-1 text-xl font-semibold text-white">All uploads</h2>
          </div>
          <div className="flex items-center gap-2 rounded-full border border-cyan-400/30 bg-cyan-500/10 px-3 py-1 text-sm font-medium text-cyan-200">
            <span className="h-1.5 w-1.5 rounded-full bg-cyan-300 animate-pulse" />
            {activeCount} active job{activeCount === 1 ? "" : "s"}
          </div>
        </div>

        {isLoading ? (
          <div className="mt-6 space-y-3">
            {Array.from({ length: 2 }).map((_, index) => (
              <div key={index} className="h-16 animate-pulse rounded-2xl border border-white/10 bg-slate-950/70" />
            ))}
          </div>
        ) : error ? (
          <div className="mt-6 rounded-2xl border border-rose-500/20 bg-rose-500/10 p-4 text-sm text-rose-200">{error}</div>
        ) : sortedUploads.length === 0 ? (
          <div className="mt-6 flex flex-col items-center justify-center gap-3 rounded-2xl border border-dashed border-white/10 bg-slate-950/70 px-6 py-14 text-center">
            <UploadCloudIcon className="h-7 w-7 text-slate-600" />
            <p className="text-slate-400">Nothing uploaded yet. Your first job will appear here with live step-by-step status.</p>
          </div>
        ) : (
          <div className="mt-6 space-y-3">
            {sortedUploads.map((video) => (
              <UploadJobCard key={video.id} video={video} />
            ))}
          </div>
        )}
      </section>
    </div>
  );
};

export default UploadsPage;
