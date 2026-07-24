import React, { useEffect, useState } from "react";
import { useIncidents } from "../context/useIncidents";
import { isActiveIncident } from "../lib/incidentPipeline";
import IncidentPipelineStepper from "../components/IncidentPipelineStepper";
import { AlertTriangleIcon, ZapIcon } from "../components/icons";

const DETAIL_POLL_MS = 3000;

const IncidentsPage = ({ onNavigate, routeParam }) => {
  const { incidents, isLoading, error, activeCount, refresh } = useIncidents();
  const [selectedId, setSelectedId] = useState(routeParam || null);
  const [detail, setDetail] = useState(null);
  const [detailError, setDetailError] = useState("");
  const [isSimulating, setIsSimulating] = useState(false);
  const [simulateError, setSimulateError] = useState("");

  const simulateIncident = async () => {
    setIsSimulating(true);
    setSimulateError("");
    try {
      const res = await fetch("/dev/simulate-incident", { method: "POST" });
      const body = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(body.error || "Unable to simulate an incident right now.");
      await refresh();
      if (body.incident_id) setSelectedId(body.incident_id);
    } catch (err) {
      console.error("Unable to simulate an incident", err);
      setSimulateError(err.message);
    } finally {
      setIsSimulating(false);
    }
  };

  const sortedIncidents = [...incidents].sort((a, b) => {
    const aActive = isActiveIncident(a);
    const bActive = isActiveIncident(b);
    if (aActive !== bActive) return aActive ? -1 : 1;
    return new Date(b.created_at) - new Date(a.created_at);
  });

  useEffect(() => {
    if (selectedId || sortedIncidents.length === 0) return;
    setSelectedId(sortedIncidents[0].id);
    // Only auto-select once, on the first incidents load — re-running this
    // on every poll would yank the user back to the top item mid-review.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sortedIncidents.length]);

  useEffect(() => {
    if (!selectedId) return undefined;

    let cancelled = false;
    const fetchDetail = async () => {
      try {
        const res = await fetch(`/incidents/${selectedId}`);
        if (!res.ok) throw new Error("Unable to load incident detail");
        const data = await res.json();
        if (!cancelled) {
          setDetail(data);
          setDetailError("");
        }
      } catch (err) {
        console.error("Unable to load incident detail", err);
        if (!cancelled) setDetailError("Unable to load this incident's detail right now.");
      }
    };

    setDetail(null);
    fetchDetail();
    const timer = window.setInterval(fetchDetail, DETAIL_POLL_MS);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [selectedId]);

  return (
    <div className="flex flex-col gap-6 lg:flex-row">
      <section className="rounded-[28px] border border-white/10 bg-slate-900/70 p-6 shadow-xl shadow-slate-950/20 lg:w-96 lg:shrink-0">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <p className="text-sm uppercase tracking-[0.3em] text-slate-400">Pipeline</p>
            <h2 className="mt-1 text-xl font-semibold text-white">All incidents</h2>
          </div>
          <div className="flex items-center gap-2 rounded-full border border-cyan-400/30 bg-cyan-500/10 px-3 py-1 text-sm font-medium text-cyan-200">
            <span className="h-1.5 w-1.5 rounded-full bg-cyan-300 animate-pulse" />
            {activeCount} active
          </div>
        </div>

        <button
          type="button"
          onClick={simulateIncident}
          disabled={isSimulating}
          className="mt-4 flex w-full items-center justify-center gap-2 rounded-full border border-amber-400/30 bg-amber-500/10 px-3.5 py-2 text-sm font-medium text-amber-200 transition hover:bg-amber-500/20 disabled:opacity-50"
        >
          <ZapIcon className="h-4 w-4" />
          {isSimulating ? "Simulating..." : "Simulate an incident (test)"}
        </button>
        {simulateError && <p className="mt-2 text-xs text-rose-300">{simulateError}</p>}

        {isLoading ? (
          <div className="mt-6 space-y-3">
            {Array.from({ length: 2 }).map((_, index) => (
              <div key={index} className="h-16 animate-pulse rounded-2xl border border-white/10 bg-slate-950/70" />
            ))}
          </div>
        ) : error ? (
          <div className="mt-6 rounded-2xl border border-rose-500/20 bg-rose-500/10 p-4 text-sm text-rose-200">{error}</div>
        ) : sortedIncidents.length === 0 ? (
          <div className="mt-6 flex flex-col items-center justify-center gap-3 rounded-2xl border border-dashed border-white/10 bg-slate-950/70 px-6 py-14 text-center">
            <AlertTriangleIcon className="h-7 w-7 text-slate-600" />
            <p className="text-slate-400">No incidents yet. A qualifying alert will appear here the moment it's detected.</p>
          </div>
        ) : (
          <ul className="mt-6 space-y-2">
            {sortedIncidents.map((incident) => (
              <li key={incident.id}>
                <button
                  type="button"
                  onClick={() => setSelectedId(incident.id)}
                  className={`w-full rounded-2xl border px-4 py-3 text-left transition-colors ${
                    selectedId === incident.id
                      ? "border-cyan-400/40 bg-cyan-500/10"
                      : "border-white/10 bg-slate-950/60 hover:border-white/20"
                  }`}
                >
                  <p className="text-sm font-medium text-white">{incident.service}</p>
                  <p className="mt-0.5 text-xs uppercase tracking-[0.15em] text-slate-500">
                    {incident.status.replace(/_/g, " ")}
                  </p>
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="flex-1 rounded-[28px] border border-white/10 bg-slate-900/70 p-6 shadow-xl shadow-slate-950/20">
        <p className="text-sm uppercase tracking-[0.3em] text-slate-400">Incident detail</p>
        {!selectedId ? (
          <p className="mt-6 text-slate-400">Select an incident to see its live status.</p>
        ) : detailError ? (
          <div className="mt-6 rounded-2xl border border-rose-500/20 bg-rose-500/10 p-4 text-sm text-rose-200">
            {detailError}
          </div>
        ) : !detail ? (
          <div className="mt-6 h-40 animate-pulse rounded-2xl border border-white/10 bg-slate-950/70" />
        ) : (
          <div className="mt-6">
            <h2 className="text-xl font-semibold text-white">{detail.service}</h2>
            {detail.status !== "resolved" && detail.status !== "escalated" && (
              <p className="mt-1 text-xs text-slate-500">Attempt {detail.attempt_count + 1} of 3</p>
            )}
            <div className="mt-5">
              <IncidentPipelineStepper incident={detail} />
            </div>

            {detail.pull_request && (
              <div className="mt-5 rounded-2xl border border-white/10 bg-slate-950/60 p-4">
                <p className="text-xs uppercase tracking-[0.2em] text-slate-500">Pull request</p>
                <button
                  type="button"
                  onClick={() => onNavigate && onNavigate("pull-requests", detail.pull_request.id)}
                  className="mt-1 block truncate text-left text-sm text-cyan-300 underline"
                >
                  {detail.pull_request.github_pr_url}
                </button>
                {detail.pull_request.review_decision && (
                  <p className="mt-1.5 text-xs text-slate-400">
                    <span
                      className={
                        detail.pull_request.review_decision === "approved"
                          ? "text-emerald-300"
                          : "text-rose-300"
                      }
                    >
                      {detail.pull_request.review_decision === "approved" ? "Approved" : "Rejected"}
                    </span>
                    {detail.pull_request.review_rationale ? ` — ${detail.pull_request.review_rationale}` : ""}
                  </p>
                )}
              </div>
            )}

            {detail.deployment && (
              <div className="mt-4 rounded-2xl border border-white/10 bg-slate-950/60 p-4">
                <p className="text-xs uppercase tracking-[0.2em] text-slate-500">Deployment</p>
                <p className="mt-1 text-sm">
                  <span
                    className={
                      detail.deployment.status === "succeeded"
                        ? "text-emerald-300"
                        : detail.deployment.status === "failed"
                        ? "text-rose-300"
                        : "text-cyan-200"
                    }
                  >
                    {detail.deployment.status}
                  </span>
                  {detail.deployment.failure_classification && (
                    <span className="text-slate-400">
                      {" "}
                      — {detail.deployment.failure_classification.replace(/_/g, " ")}
                    </span>
                  )}
                </p>
              </div>
            )}
          </div>
        )}
      </section>
    </div>
  );
};

export default IncidentsPage;
