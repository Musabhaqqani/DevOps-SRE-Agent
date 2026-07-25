import React, { useState } from "react";
import VideoPlayerContainer from "../components/VideoPlayerContainer";
import VideoCard from "../components/VideoCard";
import { useUploads } from "../context/useUploads";
import { FilmIcon, UploadCloudIcon } from "../components/icons";

const LibraryPage = ({ onNavigateToUploads }) => {
  const { uploads, isLoading, error, activeCount } = useUploads();
  const [selectedVideoId, setSelectedVideoId] = useState(null);

  const readyVideos = uploads.filter((video) => video.status === "ready");
  // No explicit selection yet: fall back to the newest ready video, derived
  // during render rather than via a setState-in-effect.
  const selectedVideo = readyVideos.find((video) => video.id === selectedVideoId) || readyVideos[0] || null;

  return (
    <div className="flex flex-col gap-8">
      <section className="overflow-hidden rounded-[28px] border border-white/10 bg-gradient-to-br from-slate-900 via-slate-900 to-slate-800 shadow-2xl shadow-slate-950/40">
        <div className="flex flex-col gap-8 p-6 sm:p-8 lg:flex-row lg:items-end lg:justify-between lg:p-10">
          <div className="max-w-2xl">
            <div className="inline-flex items-center rounded-full border border-cyan-400/30 bg-cyan-500/10 px-3 py-1 text-sm font-medium text-cyan-200">
              Enterprise Media Console
            </div>
            <h2 className="mt-4 text-3xl font-semibold tracking-tight text-white sm:text-4xl">
              Stream and manage video content at scale.
            </h2>
            <p className="mt-4 max-w-xl text-base text-slate-300">
              Upload, review, and distribute adaptive video experiences from a single, secure workspace.
            </p>
          </div>

          <div className="w-full max-w-sm rounded-2xl border border-white/10 bg-white/5 p-5 backdrop-blur">
            <p className="text-sm font-medium uppercase tracking-[0.3em] text-slate-400">Right now</p>
            <div className="mt-4 grid grid-cols-2 gap-3">
              <div className="rounded-2xl border border-white/10 bg-slate-950/70 p-3">
                <p className="text-2xl font-semibold text-white">{readyVideos.length}</p>
                <p className="text-sm text-slate-400">Ready assets</p>
              </div>
              <button
                type="button"
                onClick={onNavigateToUploads}
                className="rounded-2xl border border-white/10 bg-slate-950/70 p-3 text-left transition hover:border-cyan-400/30"
              >
                <p className="text-2xl font-semibold text-white">{activeCount}</p>
                <p className="text-sm text-slate-400">In pipeline</p>
              </button>
            </div>
          </div>
        </div>
      </section>

      <section
        data-tour="library-preview"
        className="rounded-[28px] border border-white/10 bg-slate-900/70 p-4 shadow-xl shadow-slate-950/20 sm:p-6"
      >
        {selectedVideo ? (
          <div>
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="min-w-0">
                <p className="text-sm uppercase tracking-[0.3em] text-slate-400">Now previewing</p>
                <h3 className="mt-1 truncate text-xl font-semibold text-white">
                  {selectedVideo.title || selectedVideo.original_file_name}
                </h3>
              </div>
              <span className="rounded-full border border-emerald-400/30 bg-emerald-500/10 px-3 py-1 text-sm font-medium text-emerald-300">
                Live
              </span>
            </div>
            <div className="mt-4 overflow-hidden rounded-2xl border border-white/10 bg-black">
              {selectedVideo.streamUrl ? (
                <VideoPlayerContainer src={selectedVideo.streamUrl} />
              ) : (
                <div className="flex aspect-video items-center justify-center px-6 text-center text-sm text-slate-500">
                  Preview link could not be generated right now. It will retry shortly.
                </div>
              )}
            </div>
          </div>
        ) : (
          <div className="flex flex-col items-center justify-center gap-3 rounded-2xl border border-dashed border-white/10 bg-slate-950/70 px-6 py-16 text-center">
            <FilmIcon className="h-8 w-8 text-slate-600" />
            <p className="text-slate-400">No assets are ready to preview yet.</p>
            <button
              type="button"
              onClick={onNavigateToUploads}
              className="mt-1 inline-flex items-center gap-2 rounded-full border border-cyan-400/30 bg-cyan-500/10 px-4 py-2 text-sm font-medium text-cyan-200 transition hover:bg-cyan-500/20"
            >
              <UploadCloudIcon className="h-4 w-4" />
              Go upload something
            </button>
          </div>
        )}
      </section>

      <section
        data-tour="library-grid"
        className="rounded-[28px] border border-white/10 bg-slate-900/70 p-6 shadow-xl shadow-slate-950/20"
      >
        <div className="flex flex-col gap-1 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <p className="text-sm uppercase tracking-[0.3em] text-slate-400">Media library</p>
            <h3 className="mt-1 text-xl font-semibold text-white">All ready assets</h3>
          </div>
          <span className="text-sm text-slate-500">{readyVideos.length} video{readyVideos.length === 1 ? "" : "s"}</span>
        </div>

        {isLoading ? (
          <div className="mt-6 grid gap-5 sm:grid-cols-2 xl:grid-cols-3">
            {Array.from({ length: 3 }).map((_, index) => (
              <div key={index} className="animate-pulse overflow-hidden rounded-2xl border border-white/10 bg-slate-950/70">
                <div className="aspect-video bg-slate-800" />
                <div className="p-3.5">
                  <div className="h-4 w-2/3 rounded bg-slate-800" />
                  <div className="mt-2 h-3 w-full rounded bg-slate-800" />
                </div>
              </div>
            ))}
          </div>
        ) : error ? (
          <div className="mt-6 rounded-2xl border border-rose-500/20 bg-rose-500/10 p-4 text-sm text-rose-200">{error}</div>
        ) : readyVideos.length === 0 ? (
          <div className="mt-6 rounded-2xl border border-dashed border-white/10 bg-slate-950/70 p-10 text-center text-slate-400">
            No videos are available yet. Upload your first asset to populate this workspace.
          </div>
        ) : (
          <div className="mt-6 grid gap-5 sm:grid-cols-2 xl:grid-cols-3">
            {readyVideos.map((video) => (
              <VideoCard key={video.id} video={video} isSelected={video.id === selectedVideo?.id} onSelect={setSelectedVideoId} />
            ))}
          </div>
        )}
      </section>
    </div>
  );
};

export default LibraryPage;
