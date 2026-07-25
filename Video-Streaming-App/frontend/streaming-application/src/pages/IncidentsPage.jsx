import React, { useEffect, useState } from "react";
import { useIncidents } from "../context/useIncidents";
import { isActiveIncident } from "../lib/incidentPipeline";
import IncidentPipelineStepper from "../components/IncidentPipelineStepper";
import { AlertTriangleIcon, ZapIcon } from "../components/icons";

const DETAIL_POLL_MS = 3000;

const STRESS_SCENARIOS = [
  { value: "cpu", label: "CPU spike" },
  { value: "memory", label: "Memory exhaustion" },
  { value: "latency", label: "Latency injection" },
  { value: "error", label: "Error injection" },
];

const IncidentsPage = ({ onNavigate, routeParam }) => {
  const { incidents, isLoading, error, activeCount, refresh } = useIncidents();
  const [selectedId, setSelectedId] = useState(routeParam || null);
  const [detail, setDetail] = useState(null);
  const [detailError, setDetailError] = useState("");
  const [scenario, setScenario] = useState("cpu");
  const [durationSeconds, setDurationSeconds] = useState(10);
  const [concurrency, setConcurrency] = useState(20);
  const [isStressTesting, setIsStressTesting] = useState(false);
  const [stressError, setStressError] = useState("");
  const [stressResult, setStressResult] = useState(null);

  const runStressTest = async () => {
    setIsStressTesting(true);
    setStressError("");
    setStressResult(null);
    try {
      const res = await fetch("/api/v1/dev/stress-test/run", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ scenario, durationSeconds, concurrency }),
      });
      const body = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(body.error || "Unable to run the stress test right now.");
      setStressResult(body);
      if (body.incidentReported) {
        await refresh();
        if (body.incidentId) setSelectedId(body.incidentId);
      }
    } catch (err) {
      console.error("Unable to run the stress test", err);
      setStressError(err.message);
    } finally {
      setIsStressTesting(false);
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
    let timer = null;
    // setInterval fires on a fixed clock regardless of whether the previous
    // fetch finished — under real backend latency (remote Postgres), a slow
    // response means the next poll fires while the first is still in
    // flight, piling up concurrent requests that make things progressively
    // slower. Reschedule only after each fetch settles instead.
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
      } finally {
        if (!cancelled) timer = window.setTimeout(fetchDetail, DETAIL_POLL_MS);
      }
    };

    setDetail(null);
    fetchDetail();
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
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

        <div data-tour="stress-test-panel" className="mt-4 rounded-2xl border border-amber-400/20 bg-amber-500/5 p-3.5">
          <p className="text-xs font-semibold uppercase tracking-[0.15em] text-amber-200/80">
            Stress test
          </p>
          <p className="mt-1 text-xs text-slate-400">
            Fires real load at the streaming app's own APIs. A breached threshold reports a
            genuine incident, the same way a real production failure would.
          </p>

          <div className="mt-3 flex flex-col gap-2">
            <select
              value={scenario}
              onChange={(event) => setScenario(event.target.value)}
              disabled={isStressTesting}
              className="rounded-lg border border-white/10 bg-slate-950/70 px-2.5 py-1.5 text-sm text-slate-200 disabled:opacity-50"
            >
              {STRESS_SCENARIOS.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>

            <div className="flex gap-2">
              <label className="flex flex-1 flex-col gap-1 text-[11px] text-slate-500">
                Duration (s)
                <input
                  type="number"
                  min={1}
                  max={30}
                  value={durationSeconds}
                  onChange={(event) => setDurationSeconds(Number(event.target.value))}
                  disabled={isStressTesting}
                  className="rounded-lg border border-white/10 bg-slate-950/70 px-2.5 py-1.5 text-sm text-slate-200 disabled:opacity-50"
                />
              </label>
              <label className="flex flex-1 flex-col gap-1 text-[11px] text-slate-500">
                Concurrency
                <input
                  type="number"
                  min={1}
                  max={50}
                  value={concurrency}
                  onChange={(event) => setConcurrency(Number(event.target.value))}
                  disabled={isStressTesting}
                  className="rounded-lg border border-white/10 bg-slate-950/70 px-2.5 py-1.5 text-sm text-slate-200 disabled:opacity-50"
                />
              </label>
            </div>

            <button
              type="button"
              onClick={runStressTest}
              disabled={isStressTesting}
              className="flex w-full items-center justify-center gap-2 rounded-full border border-amber-400/30 bg-amber-500/10 px-3.5 py-2 text-sm font-medium text-amber-200 transition hover:bg-amber-500/20 disabled:opacity-50"
            >
              <ZapIcon className="h-4 w-4" />
              {isStressTesting ? "Running..." : "Run stress test"}
            </button>
          </div>

          {stressError && <p className="mt-2 text-xs text-rose-300">{stressError}</p>}

          {stressResult && (
            <div className="mt-3 rounded-xl border border-white/10 bg-slate-950/60 p-2.5 text-xs text-slate-300">
              <p>
                {stressResult.requests} requests · {stressResult.errors} errors (
                {(stressResult.errorRate * 100).toFixed(1)}%)
              </p>
              <p className="mt-0.5">
                avg {stressResult.avgLatencyMs}ms · p95 {stressResult.p95LatencyMs}ms
              </p>
              {stressResult.incidentReported ? (
                <p className="mt-1.5 font-medium text-amber-200">
                  Threshold breached — a real incident was reported.
                </p>
              ) : (
                <p className="mt-1.5 text-slate-500">No threshold breach — nothing reported.</p>
              )}
            </div>
          )}
        </div>

        <div data-tour="incidents-list">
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
        </div>
      </section>

      <section data-tour="incident-detail" className="flex-1 rounded-[28px] border border-white/10 bg-slate-900/70 p-6 shadow-xl shadow-slate-950/20">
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
          </div>
        )}
      </section>
    </div>
  );
};

export default IncidentsPage;
