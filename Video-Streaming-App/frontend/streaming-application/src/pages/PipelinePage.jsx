import React, { useCallback, useEffect, useState } from "react";
import PipelineStageTracker from "../components/PipelineStageTracker";
import { PipelineIcon } from "../components/icons";

const POLL_MS = 2000;

const STATUS_STYLES = {
  succeeded: "text-emerald-300",
  failed: "text-rose-300",
  running: "text-cyan-200",
};

const DeploymentCard = ({ deployment }) => (
  <div className="rounded-2xl border border-white/10 bg-slate-950/60 p-4">
    <div className="flex flex-wrap items-center justify-between gap-2">
      <div className="min-w-0">
        <p className="text-sm font-medium text-white">{deployment.service}</p>
        <p className="truncate text-xs text-slate-500">{deployment.pull_request_url}</p>
      </div>
      <span
        className={`rounded-full bg-white/[0.04] px-2.5 py-1 text-[10px] font-semibold uppercase tracking-wider ${
          STATUS_STYLES[deployment.status] || "text-slate-400"
        }`}
      >
        {deployment.status}
        {deployment.failure_classification ? ` — ${deployment.failure_classification.replace(/_/g, " ")}` : ""}
      </span>
    </div>
    <div className="mt-4">
      <PipelineStageTracker stages={deployment.pipeline_stages} />
    </div>
  </div>
);

const PipelinePage = () => {
  const [deployments, setDeployments] = useState([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState("");

  const fetchDeployments = useCallback(async () => {
    try {
      const res = await fetch("/deployments");
      if (!res.ok) throw new Error("Unable to load deployments");
      const data = await res.json();
      setDeployments(Array.isArray(data) ? data : []);
      setError("");
    } catch (err) {
      console.error("Unable to load deployments", err);
      setError("Unable to load the build pipeline right now.");
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchDeployments();
    const timer = window.setInterval(fetchDeployments, POLL_MS);
    return () => window.clearInterval(timer);
  }, [fetchDeployments]);

  return (
    <div className="flex flex-col gap-6">
      <div className="rounded-2xl border border-amber-400/30 bg-amber-500/10 px-4 py-3 text-xs text-amber-100">
        <strong className="font-semibold">Mocked for hackathon purposes:</strong> checkout/install/
        tests/provision are staged for a live, presenter-friendly progress bar — no real GitHub Actions
        run backs those yet. <strong className="font-semibold">Deploy to dev and Health check are
        real:</strong> the merged fix is actually applied to the running{" "}
        <code className="rounded bg-black/20 px-1 py-0.5">node-backend</code> service and it's genuinely
        restarted on it.
      </div>

      <section className="rounded-[28px] border border-white/10 bg-slate-900/70 p-6 shadow-xl shadow-slate-950/20">
        <p className="text-sm uppercase tracking-[0.3em] text-slate-400">Build pipeline</p>
        <h2 className="mt-1 text-xl font-semibold text-white">Deployments</h2>

        {isLoading ? (
          <div className="mt-6 space-y-3">
            {Array.from({ length: 2 }).map((_, index) => (
              <div key={index} className="h-24 animate-pulse rounded-2xl border border-white/10 bg-slate-950/70" />
            ))}
          </div>
        ) : error ? (
          <div className="mt-6 rounded-2xl border border-rose-500/20 bg-rose-500/10 p-4 text-sm text-rose-200">
            {error}
          </div>
        ) : deployments.length === 0 ? (
          <div className="mt-6 flex flex-col items-center justify-center gap-3 rounded-2xl border border-dashed border-white/10 bg-slate-950/70 px-6 py-14 text-center">
            <PipelineIcon className="h-7 w-7 text-slate-600" />
            <p className="text-slate-400">
              No deployments yet. Approve a pull request to kick one off.
            </p>
          </div>
        ) : (
          <div className="mt-6 space-y-4">
            {deployments.map((deployment) => (
              <DeploymentCard key={deployment.id} deployment={deployment} />
            ))}
          </div>
        )}
      </section>
    </div>
  );
};

export default PipelinePage;
