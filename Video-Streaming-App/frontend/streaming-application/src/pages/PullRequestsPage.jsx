import React, { useCallback, useEffect, useState } from "react";
import { GitPullRequestIcon } from "../components/icons";

const POLL_MS = 4000;

const DecisionBadge = ({ decision }) => {
  if (decision === "approved") {
    return (
      <span className="rounded-full bg-emerald-500/15 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-emerald-300">
        Approved
      </span>
    );
  }
  if (decision === "rejected") {
    return (
      <span className="rounded-full bg-rose-500/15 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-rose-300">
        Changes requested
      </span>
    );
  }
  return (
    <span className="rounded-full bg-cyan-500/15 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-cyan-200">
      Awaiting review
    </span>
  );
};

const PullRequestsPage = () => {
  const [pullRequests, setPullRequests] = useState([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState("");
  const [selectedId, setSelectedId] = useState(null);
  const [rejectDraft, setRejectDraft] = useState("");
  const [actionError, setActionError] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);

  const fetchPullRequests = useCallback(async () => {
    try {
      const res = await fetch("/pull-requests");
      if (!res.ok) throw new Error("Unable to load pull requests");
      const data = await res.json();
      setPullRequests(Array.isArray(data) ? data : []);
      setError("");
    } catch (err) {
      console.error("Unable to load pull requests", err);
      setError("Unable to load pull requests right now.");
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchPullRequests();
    const timer = window.setInterval(fetchPullRequests, POLL_MS);
    return () => window.clearInterval(timer);
  }, [fetchPullRequests]);

  useEffect(() => {
    if (selectedId || pullRequests.length === 0) return;
    setSelectedId(pullRequests[0].id);
    // Only auto-select once, on first load — re-running this every poll
    // would yank the user away from the PR they're mid-review on.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pullRequests.length]);

  const selected = pullRequests.find((pr) => pr.id === selectedId) || null;
  const awaitingReview =
    !!selected && selected.review_decision === null && selected.incident_status === "pr_raised";

  const approve = async () => {
    if (!selected) return;
    setIsSubmitting(true);
    setActionError("");
    try {
      const res = await fetch(`/pull-requests/${selected.id}/approve`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({}),
      });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.error || "Unable to approve this pull request.");
      }
      await fetchPullRequests();
    } catch (err) {
      console.error("Unable to approve pull request", err);
      setActionError(err.message);
    } finally {
      setIsSubmitting(false);
    }
  };

  const reject = async () => {
    if (!selected || !rejectDraft.trim()) return;
    setIsSubmitting(true);
    setActionError("");
    try {
      const res = await fetch(`/pull-requests/${selected.id}/reject`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ feedback_notes: rejectDraft.trim() }),
      });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.error || "Unable to reject this pull request.");
      }
      setRejectDraft("");
      await fetchPullRequests();
    } catch (err) {
      console.error("Unable to reject pull request", err);
      setActionError(err.message);
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="flex flex-col gap-6">
      <div className="rounded-2xl border border-amber-400/30 bg-amber-500/10 px-4 py-3 text-xs text-amber-100">
        <strong className="font-semibold">Mocked for hackathon purposes:</strong> this review screen
        stands in for GitHub — no real GitHub repository is involved (see{" "}
        <code className="rounded bg-black/20 px-1 py-0.5">agents-service/scripts/local_fake_repo.py</code>
        ). Approving or requesting changes here drives the real agent pipeline underneath, exactly like
        a real PR review would.
      </div>

      <div className="flex flex-col gap-6 lg:flex-row">
        <section className="rounded-[28px] border border-white/10 bg-slate-900/70 p-6 shadow-xl shadow-slate-950/20 lg:w-96 lg:shrink-0">
          <p className="text-sm uppercase tracking-[0.3em] text-slate-400">Fake GitHub</p>
          <h2 className="mt-1 text-xl font-semibold text-white">Pull requests</h2>

          {isLoading ? (
            <div className="mt-6 space-y-3">
              {Array.from({ length: 2 }).map((_, index) => (
                <div key={index} className="h-16 animate-pulse rounded-2xl border border-white/10 bg-slate-950/70" />
              ))}
            </div>
          ) : error ? (
            <div className="mt-6 rounded-2xl border border-rose-500/20 bg-rose-500/10 p-4 text-sm text-rose-200">
              {error}
            </div>
          ) : pullRequests.length === 0 ? (
            <div className="mt-6 flex flex-col items-center justify-center gap-3 rounded-2xl border border-dashed border-white/10 bg-slate-950/70 px-6 py-14 text-center">
              <GitPullRequestIcon className="h-7 w-7 text-slate-600" />
              <p className="text-slate-400">
                No pull requests yet. A validated fix will show up here for review.
              </p>
            </div>
          ) : (
            <ul className="mt-6 space-y-2">
              {pullRequests.map((pr) => (
                <li key={pr.id}>
                  <button
                    type="button"
                    onClick={() => setSelectedId(pr.id)}
                    className={`w-full rounded-2xl border px-4 py-3 text-left transition-colors ${
                      selectedId === pr.id
                        ? "border-cyan-400/40 bg-cyan-500/10"
                        : "border-white/10 bg-slate-950/60 hover:border-white/20"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <p className="text-sm font-medium text-white">{pr.service}</p>
                      <DecisionBadge decision={pr.review_decision} />
                    </div>
                    <p className="mt-0.5 text-xs text-slate-500">
                      #{pr.github_pr_number} · attempt {pr.attempt_number}
                    </p>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="flex-1 rounded-[28px] border border-white/10 bg-slate-900/70 p-6 shadow-xl shadow-slate-950/20">
          <p className="text-sm uppercase tracking-[0.3em] text-slate-400">Diff review</p>
          {!selected ? (
            <p className="mt-6 text-slate-400">Select a pull request to review its diff.</p>
          ) : (
            <div className="mt-6">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <h2 className="text-xl font-semibold text-white">{selected.service}</h2>
                <DecisionBadge decision={selected.review_decision} />
              </div>
              <a
                href={selected.github_pr_url}
                className="mt-1 block truncate text-xs text-cyan-300"
                onClick={(event) => event.preventDefault()}
              >
                {selected.github_pr_url}
              </a>

              {selected.root_cause_summary && (
                <p className="mt-3 rounded-lg border border-cyan-400/20 bg-cyan-500/10 px-2.5 py-2 text-xs text-cyan-100">
                  {selected.root_cause_summary}
                </p>
              )}

              <pre className="mt-4 max-h-96 overflow-auto whitespace-pre-wrap rounded-lg bg-black/30 px-3 py-2.5 text-xs text-slate-300">
                {selected.diff}
              </pre>

              {selected.review_decision ? (
                <div
                  className={`mt-4 rounded-xl border px-3 py-2.5 text-xs ${
                    selected.review_decision === "approved"
                      ? "border-emerald-400/20 bg-emerald-500/10 text-emerald-100"
                      : "border-rose-400/20 bg-rose-500/10 text-rose-100"
                  }`}
                >
                  {selected.review_decision === "approved" ? "Approved" : "Changes requested"}
                  {selected.review_rationale ? ` — ${selected.review_rationale}` : ""}
                </div>
              ) : awaitingReview ? (
                <div className="mt-5 flex flex-col gap-3">
                  <button
                    type="button"
                    onClick={approve}
                    disabled={isSubmitting}
                    className="rounded-full border border-emerald-400/30 bg-emerald-500/15 px-4 py-2 text-sm font-medium text-emerald-200 transition hover:bg-emerald-500/25 disabled:opacity-50"
                  >
                    Approve &amp; merge
                  </button>
                  <textarea
                    value={rejectDraft}
                    onChange={(event) => setRejectDraft(event.target.value)}
                    placeholder="What needs to change before this can merge?"
                    rows={3}
                    className="rounded-xl border border-white/10 bg-slate-950/70 px-3 py-2 text-sm text-slate-100 placeholder:text-slate-600 focus:border-cyan-400/40 focus:outline-none"
                  />
                  <button
                    type="button"
                    onClick={reject}
                    disabled={isSubmitting || !rejectDraft.trim()}
                    className="rounded-full border border-rose-400/30 bg-rose-500/10 px-4 py-2 text-sm font-medium text-rose-200 transition hover:bg-rose-500/20 disabled:opacity-50"
                  >
                    Request changes
                  </button>
                  {actionError && <p className="text-xs text-rose-300">{actionError}</p>}
                </div>
              ) : (
                <p className="mt-4 text-xs text-slate-500">
                  Incident is at &ldquo;{selected.incident_status}&rdquo; — not awaiting review.
                </p>
              )}
            </div>
          )}
        </section>
      </div>
    </div>
  );
};

export default PullRequestsPage;
