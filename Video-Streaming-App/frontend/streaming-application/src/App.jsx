import React, { useEffect, useState } from "react";
import Upload from "./components/Upload";
import VideoPlayerContainer from "./components/VideoPlayerContainer";

const statusBadgeStyles = {
  pending: "bg-amber-500/15 text-amber-300",
  processing: "bg-sky-500/15 text-sky-300",
  ready: "bg-emerald-500/15 text-emerald-300",
};

function App() {
  const [videos, setVideos] = useState([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState("");
  const [refreshKey, setRefreshKey] = useState(0);
  const [selectedVideoId, setSelectedVideoId] = useState(null);
  const [lastUpdatedVideoId, setLastUpdatedVideoId] = useState(null);

  useEffect(() => {
    const getUploadedVideos = async () => {
      try {
        setIsLoading(true);
        setError("");
        const uploadRes = await fetch("/api/v1/getDashboardData", {
          method: "GET",
        });

        if (!uploadRes.ok) {
          throw new Error("Unable to load dashboard data");
        }

        const response = await uploadRes.json();
        const nextVideos = Array.isArray(response) ? response : [];
        setVideos(nextVideos);

        if (nextVideos.length > 0) {
          const latestVideo = nextVideos[0];
          setSelectedVideoId((prev) => prev ?? latestVideo.id);
        } else {
          setSelectedVideoId(null);
        }
      } catch (err) {
        console.error("Unable to get dashboard data", err);
        setError("Unable to load dashboard data right now.");
        setVideos([]);
        setSelectedVideoId(null);
      } finally {
        setIsLoading(false);
      }
    };

    getUploadedVideos();
  }, [refreshKey]);

  const refreshDashboard = () => setRefreshKey((prev) => prev + 1);

  useEffect(() => {
    if (!lastUpdatedVideoId) return;

    const timer = window.setTimeout(() => {
      setLastUpdatedVideoId(null);
    }, 4000);

    return () => window.clearTimeout(timer);
  }, [lastUpdatedVideoId]);

  useEffect(() => {
    if (!lastUpdatedVideoId) return;

    const pollForStatus = async () => {
      try {
        const response = await fetch(`/api/v1/video-status/${lastUpdatedVideoId}`);
        if (!response.ok) return;

        const data = await response.json();
        if (data.status === "ready") {
          refreshDashboard();
          setLastUpdatedVideoId(null);
        }
      } catch (err) {
        console.error("Unable to poll video status", err);
      }
    };

    const intervalId = window.setInterval(pollForStatus, 3000);
    return () => window.clearInterval(intervalId);
  }, [lastUpdatedVideoId]);

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100">
      <div className="mx-auto flex max-w-7xl flex-col gap-8 px-4 py-8 sm:px-6 lg:px-8">
        <header className="overflow-hidden rounded-[28px] border border-white/10 bg-gradient-to-br from-slate-900 via-slate-900 to-slate-800 shadow-2xl shadow-slate-950/40">
          <div className="flex flex-col gap-8 p-8 lg:flex-row lg:items-end lg:justify-between lg:p-10">
            <div className="max-w-2xl">
              <div className="inline-flex items-center rounded-full border border-cyan-400/30 bg-cyan-500/10 px-3 py-1 text-sm font-medium text-cyan-200">
                Enterprise Media Console
              </div>
              <h1 className="mt-4 text-4xl font-semibold tracking-tight text-white sm:text-5xl">
                Stream and manage video content at scale.
              </h1>
              <p className="mt-4 max-w-xl text-lg text-slate-300">
                Upload, review, and distribute high-quality video experiences from a single, secure workspace.
              </p>
            </div>

            <div className="w-full max-w-sm rounded-2xl border border-white/10 bg-white/5 p-5 backdrop-blur">
              <p className="text-sm font-medium uppercase tracking-[0.3em] text-slate-400">
                Today at a glance
              </p>
              <div className="mt-4 grid grid-cols-2 gap-3">
                <div className="rounded-2xl border border-white/10 bg-slate-950/70 p-3">
                  <p className="text-2xl font-semibold text-white">{videos.length}</p>
                  <p className="text-sm text-slate-400">Ready assets</p>
                </div>
                <div className="rounded-2xl border border-white/10 bg-slate-950/70 p-3">
                  <p className="text-2xl font-semibold text-white">99.2%</p>
                  <p className="text-sm text-slate-400">Availability</p>
                </div>
              </div>
            </div>
          </div>
        </header>

        <div className="grid gap-6 xl:grid-cols-[1.1fr_0.9fr]">
          <Upload
            onUploadComplete={(videoId) => {
              if (videoId) {
                setLastUpdatedVideoId(videoId);
              }
              refreshDashboard();
            }}
          />

          <div className="rounded-[28px] border border-white/10 bg-slate-900/70 p-6 shadow-xl shadow-slate-950/20">
            <div className="flex items-center justify-between">
              <div>
                <p className="text-sm uppercase tracking-[0.3em] text-slate-400">Workflow</p>
                <h2 className="mt-1 text-xl font-semibold text-white">What happens next</h2>
              </div>
              <div className="rounded-full border border-emerald-400/30 bg-emerald-500/10 px-3 py-1 text-sm font-medium text-emerald-300">
                Live
              </div>
            </div>

            <div className="mt-6 space-y-4">
              {[
                { title: "Secure upload", body: "Your video is signed and transferred into the enterprise storage layer." },
                { title: "Transcoding orchestration", body: "The processing pipeline prepares adaptive streams for delivery." },
                { title: "Playback delivery", body: "Ready assets appear instantly in the media library for downstream use." },
              ].map((step, index) => (
                <div key={step.title} className="rounded-2xl border border-white/10 bg-slate-950/70 p-4">
                  <div className="flex items-start gap-3">
                    <div className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-cyan-500/15 text-sm font-semibold text-cyan-200">
                      {index + 1}
                    </div>
                    <div>
                      <h3 className="text-sm font-semibold text-white">{step.title}</h3>
                      <p className="mt-1 text-sm text-slate-400">{step.body}</p>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>

        <section className="rounded-[28px] border border-white/10 bg-slate-900/70 p-6 shadow-xl shadow-slate-950/20">
          <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
            <div>
              <p className="text-sm uppercase tracking-[0.3em] text-slate-400">Media library</p>
              <h2 className="mt-1 text-2xl font-semibold text-white">Managed video catalog</h2>
            </div>
            <div className="rounded-full border border-white/10 bg-white/5 px-3 py-1 text-sm text-slate-300">
              Adaptive playback ready
            </div>
          </div>

          {isLoading ? (
            <div className="mt-6 grid gap-6 lg:grid-cols-2">
              {Array.from({ length: 2 }).map((_, index) => (
                <div key={index} className="animate-pulse rounded-3xl border border-white/10 bg-slate-950/70 p-4">
                  <div className="h-40 rounded-2xl bg-slate-800" />
                  <div className="mt-4 h-4 w-24 rounded bg-slate-800" />
                  <div className="mt-3 h-3 w-full rounded bg-slate-800" />
                </div>
              ))}
            </div>
          ) : error ? (
            <div className="mt-6 rounded-2xl border border-rose-500/20 bg-rose-500/10 p-4 text-sm text-rose-200">
              {error}
            </div>
          ) : videos.length === 0 ? (
            <div className="mt-6 rounded-2xl border border-dashed border-white/10 bg-slate-950/70 p-10 text-center text-slate-400">
              No videos are available yet. Upload your first asset to populate this workspace.
            </div>
          ) : (
            <div className="mt-6 grid gap-6 lg:grid-cols-2">
              {videos.map((video) => {
                const status = video.status || "ready";
                const isSelected = selectedVideoId ? video.id === selectedVideoId : false;
                return (
                  <div key={video.id} className={`overflow-hidden rounded-3xl border bg-slate-950/70 ${isSelected ? "border-cyan-400/40 ring-1 ring-cyan-400/20" : "border-white/10"}`}>
                    <div className="border-b border-white/10 p-4">
                      <div className="flex items-center justify-between gap-3">
                        <div>
                          <p className="text-sm font-semibold text-white">Video #{video.id}</p>
                          <p className="text-sm text-slate-400">{video.original_file_name || "Uploaded asset"}</p>
                        </div>
                        <span className={`rounded-full px-3 py-1 text-xs font-semibold uppercase tracking-[0.2em] ${statusBadgeStyles[status] || statusBadgeStyles.ready}`}>
                          {status}
                        </span>
                      </div>
                    </div>
                    <div className="p-4">
                      <VideoPlayerContainer src={video.streamUrl} />
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}

export default App;
