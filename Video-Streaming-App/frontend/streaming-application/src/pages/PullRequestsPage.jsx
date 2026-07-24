import React, { useCallback, useEffect, useMemo, useState } from "react";
import DiffViewer from "../components/DiffViewer";
import {
  PlayCircleIcon,
  PullRequestClosedIcon,
  PullRequestMergedIcon,
  PullRequestOpenIcon,
} from "../components/icons";

const POLL_MS = 4000;
const REVIEWER_NAME_KEY = "sre-agent-reviewer-name";

function statusOf(pr) {
  if (pr.review_decision === "approved") return "merged";
  if (pr.review_decision === "rejected") return "closed";
  return "open";
}

const STATUS_META = {
  open: { label: "Open", Icon: PullRequestOpenIcon, pill: "bg-[#238636] text-white", icon: "text-[#3fb950]" },
  merged: { label: "Merged", Icon: PullRequestMergedIcon, pill: "bg-[#8957e5] text-white", icon: "text-[#a371f7]" },
  closed: { label: "Closed", Icon: PullRequestClosedIcon, pill: "bg-[#da3633] text-white", icon: "text-[#f85149]" },
};

const StatusPill = ({ status }) => {
  const meta = STATUS_META[status];
  const Icon = meta.Icon;
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-semibold ${meta.pill}`}>
      <Icon className="h-3.5 w-3.5" />
      {meta.label}
    </span>
  );
};

const prTitle = (pr) => `Fix: ${pr.service}`;

const PullRequestsPage = ({ onNavigate, routeParam }) => {
  const [pullRequests, setPullRequests] = useState([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState("");
  const [selectedId, setSelectedId] = useState(routeParam || null);
  const [rejectDraft, setRejectDraft] = useState("");
  const [actionError, setActionError] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [activeTab, setActiveTab] = useState("conversation");
  const [reviewerName, setReviewerName] = useState(() => {
    try {
      return window.localStorage.getItem(REVIEWER_NAME_KEY) || "";
    } catch {
      return "";
    }
  });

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

  useEffect(() => {
    try {
      window.localStorage.setItem(REVIEWER_NAME_KEY, reviewerName);
    } catch {
      // Private-browsing / storage-disabled: attribution is cosmetic, safe to skip.
    }
  }, [reviewerName]);

  const selected = pullRequests.find((pr) => pr.id === selectedId) || null;
  const awaitingReview =
    !!selected && selected.review_decision === null && selected.incident_status === "pr_raised";
  const status = useMemo(() => (selected ? statusOf(selected) : "open"), [selected]);

  const approve = async () => {
    if (!selected) return;
    setIsSubmitting(true);
    setActionError("");
    try {
      const name = reviewerName.trim();
      const res = await fetch(`/pull-requests/${selected.id}/approve`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(name ? { rationale: `Approved by ${name}.` } : {}),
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

  const triggerBuild = async () => {
    if (!selected) return;
    setIsSubmitting(true);
    setActionError("");
    try {
      const res = await fetch(`/pull-requests/${selected.id}/trigger-build`, { method: "POST" });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.error || "Unable to trigger a build for this pull request.");
      }
      await fetchPullRequests();
    } catch (err) {
      console.error("Unable to trigger a build", err);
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
      const name = reviewerName.trim();
      const feedback = name ? `${rejectDraft.trim()} — requested by ${name}.` : rejectDraft.trim();
      const res = await fetch(`/pull-requests/${selected.id}/reject`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ feedback_notes: feedback }),
      });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.error || "Unable to reject this pull request.");
      }
      setRejectDraft("");
      // The PR is now closed (review_decision: "rejected"); the agent picks
      // this up off the pr_rejected event and re-runs the Fixer with this
      // feedback in the background. Send the reviewer to the Incidents tab
      // to watch that retry happen live, instead of leaving them looking at
      // a PR that's now closed with nothing left to do here.
      if (onNavigate) {
        onNavigate("incidents", selected.incident_id);
      } else {
        await fetchPullRequests();
      }
    } catch (err) {
      console.error("Unable to reject pull request", err);
      setActionError(err.message);
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="flex flex-col gap-4">
      <div className="rounded-md border border-amber-400/30 bg-amber-500/10 px-4 py-3 text-xs text-amber-100">
        <strong className="font-semibold">Mocked for hackathon purposes:</strong> this screen is styled
        after GitHub&rsquo;s pull request UI but stands in for GitHub — no real GitHub repository is
        involved (see{" "}
        <code className="rounded bg-black/20 px-1 py-0.5">agents-service/scripts/local_fake_repo.py</code>
        ). Approving or requesting changes here drives the real agent pipeline underneath, exactly like a
        real PR review would.
      </div>

      <div className="flex flex-wrap items-center gap-2 rounded-md border border-[#30363d] bg-[#161b22] px-4 py-2.5 text-sm">
        <label htmlFor="reviewer-name" className="text-[#8b949e]">
          Reviewing as
        </label>
        <input
          id="reviewer-name"
          type="text"
          value={reviewerName}
          onChange={(event) => setReviewerName(event.target.value)}
          placeholder="your name"
          className="min-w-0 flex-1 rounded border border-[#30363d] bg-[#0d1117] px-2 py-1 text-[#c9d1d9] placeholder:text-[#484f58] focus:border-[#58a6ff] focus:outline-none sm:max-w-[220px]"
        />
        <span className="text-xs text-[#484f58]">
          Whoever is signed in here decides the merge — and separately, whether to trigger a build.
        </span>
      </div>

      <div className="overflow-hidden rounded-md border border-[#30363d] bg-[#0d1117] text-[#c9d1d9]">
        <div className="flex flex-col lg:flex-row">
          <div className="border-b border-[#30363d] lg:w-80 lg:shrink-0 lg:border-b-0 lg:border-r">
            <div className="border-b border-[#30363d] bg-[#161b22] px-4 py-3">
              <span className="text-sm font-semibold text-[#c9d1d9]">video-streaming-app</span>
              <span className="ml-1.5 text-sm text-[#8b949e]">pull requests</span>
            </div>

            {isLoading ? (
              <div className="space-y-2 p-3">
                {Array.from({ length: 2 }).map((_, index) => (
                  <div key={index} className="h-14 animate-pulse rounded-md bg-[#161b22]" />
                ))}
              </div>
            ) : error ? (
              <div className="p-4 text-sm text-[#f85149]">{error}</div>
            ) : pullRequests.length === 0 ? (
              <div className="flex flex-col items-center gap-3 px-6 py-14 text-center">
                <PullRequestOpenIcon className="h-6 w-6 text-[#484f58]" />
                <p className="text-sm text-[#8b949e]">
                  No pull requests yet. A validated fix will show up here for review.
                </p>
              </div>
            ) : (
              <ul className="divide-y divide-[#21262d]">
                {pullRequests.map((pr) => {
                  const prStatus = statusOf(pr);
                  const meta = STATUS_META[prStatus];
                  const Icon = meta.Icon;
                  return (
                    <li key={pr.id}>
                      <button
                        type="button"
                        onClick={() => {
                          setSelectedId(pr.id);
                          setActiveTab("conversation");
                        }}
                        className={`flex w-full items-start gap-3 px-4 py-3 text-left transition-colors hover:bg-[#161b22] ${
                          selectedId === pr.id ? "bg-[#161b22]" : ""
                        }`}
                      >
                        <Icon className={`mt-0.5 h-4 w-4 shrink-0 ${meta.icon}`} />
                        <span className="min-w-0 flex-1">
                          <span className="block truncate text-sm font-medium text-[#c9d1d9]">
                            {prTitle(pr)}
                          </span>
                          <span className="mt-0.5 block text-xs text-[#8b949e]">
                            #{pr.github_pr_number} opened by sre-agent · attempt {pr.attempt_number}
                          </span>
                        </span>
                      </button>
                    </li>
                  );
                })}
              </ul>
            )}
          </div>

          <div className="min-w-0 flex-1">
            {!selected ? (
              <p className="px-6 py-14 text-center text-sm text-[#8b949e]">
                Select a pull request to review its diff.
              </p>
            ) : (
              <div>
                <div className="border-b border-[#30363d] px-6 py-4">
                  <h2 className="text-xl font-semibold text-[#e6edf3]">
                    {prTitle(selected)}{" "}
                    <span className="font-normal text-[#8b949e]">#{selected.github_pr_number}</span>
                  </h2>
                  <div className="mt-2 flex flex-wrap items-center gap-2">
                    <StatusPill status={status} />
                    <span className="text-sm text-[#8b949e]">
                      <strong className="font-semibold text-[#c9d1d9]">sre-agent</strong> wants to merge
                      into <code className="rounded bg-[#161b22] px-1.5 py-0.5 text-xs">main</code> from{" "}
                      <code className="rounded bg-[#161b22] px-1.5 py-0.5 text-xs">
                        fix/{selected.incident_id.slice(0, 8)}
                      </code>
                    </span>
                  </div>
                </div>

                <div className="flex gap-1 border-b border-[#30363d] px-4">
                  {[
                    { id: "conversation", label: "Conversation" },
                    { id: "files", label: "Files changed" },
                  ].map((tab) => (
                    <button
                      key={tab.id}
                      type="button"
                      onClick={() => setActiveTab(tab.id)}
                      className={`border-b-2 px-3 py-2.5 text-sm font-medium transition-colors ${
                        activeTab === tab.id
                          ? "border-[#f78166] text-[#e6edf3]"
                          : "border-transparent text-[#8b949e] hover:text-[#c9d1d9]"
                      }`}
                    >
                      {tab.label}
                    </button>
                  ))}
                </div>

                <div className="flex flex-col gap-5 px-6 py-5 lg:flex-row">
                  <div className="min-w-0 flex-1">
                    {activeTab === "conversation" ? (
                      <div className="flex flex-col gap-3">
                        {selected.root_cause_summary && (
                          <div className="rounded-md border border-[#30363d] bg-[#161b22] px-4 py-3 text-sm text-[#c9d1d9]">
                            <p className="mb-1 text-xs font-semibold uppercase tracking-wide text-[#8b949e]">
                              Root cause (RCA agent)
                            </p>
                            {selected.root_cause_summary}
                          </div>
                        )}
                        {selected.review_decision && (
                          <div
                            className={`rounded-md border px-4 py-3 text-sm ${
                              selected.review_decision === "approved"
                                ? "border-[#2ea04333] bg-[#0d3321] text-[#7ee2a8]"
                                : "border-[#da363333] bg-[#3c1618] text-[#ffb3ab]"
                            }`}
                          >
                            <p className="font-semibold">
                              {selected.review_decision === "approved" ? "Merged" : "Changes requested"}
                            </p>
                            {(selected.review_rationale || selected.feedback_notes) && (
                              <p className="mt-1 text-[#8b949e]">
                                {selected.review_rationale || selected.feedback_notes}
                              </p>
                            )}
                          </div>
                        )}
                        {!selected.root_cause_summary && !selected.review_decision && (
                          <p className="text-sm text-[#8b949e]">No activity yet.</p>
                        )}
                      </div>
                    ) : (
                      <DiffViewer diff={selected.diff} />
                    )}
                  </div>

                  <aside className="flex w-full flex-col gap-4 text-xs lg:w-56 lg:shrink-0">
                    <div>
                      <p className="mb-2 font-semibold text-[#c9d1d9]">Reviewers</p>
                      {selected.review_decision ? (
                        <p className={selected.review_decision === "approved" ? "text-[#3fb950]" : "text-[#f85149]"}>
                          {selected.review_decision === "approved" ? "✓ Approved" : "✕ Changes requested"}
                        </p>
                      ) : (
                        <p className="text-[#8b949e]">Awaiting review</p>
                      )}
                    </div>
                    <div>
                      <p className="mb-2 font-semibold text-[#c9d1d9]">Labels</p>
                      <div className="flex flex-wrap gap-1.5">
                        <span className="rounded-full bg-[#302b63] px-2 py-0.5 text-[#c7b9ff]">
                          automated-fix
                        </span>
                        <span className="rounded-full bg-[#21262d] px-2 py-0.5 text-[#8b949e]">
                          incident:{selected.incident_id.slice(0, 8)}
                        </span>
                      </div>
                    </div>
                  </aside>
                </div>

                <div className="border-t border-[#30363d] px-6 py-5">
                  {selected.review_decision === "approved" && selected.incident_status === "reviewed" ? (
                    <div className="flex flex-col gap-3">
                      <div className="flex items-center gap-2 rounded-md border border-[#8957e533] bg-[#8957e51a] px-4 py-3 text-sm text-[#d2b8ff]">
                        <PullRequestMergedIcon className="h-4 w-4 shrink-0" />
                        <span className="font-semibold">
                          Pull request merged
                          {selected.review_rationale ? ` — ${selected.review_rationale}` : ""}
                        </span>
                      </div>
                      <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
                        <button
                          type="button"
                          onClick={triggerBuild}
                          disabled={isSubmitting}
                          className="inline-flex items-center justify-center gap-2 rounded-md bg-[#1f6feb] px-4 py-2 text-sm font-semibold text-white transition hover:bg-[#388bfd] disabled:opacity-50"
                        >
                          <PlayCircleIcon className="h-4 w-4" />
                          Trigger build
                        </button>
                        <span className="text-xs text-[#8b949e]">
                          No build has run yet — nothing deploys until you trigger one.
                        </span>
                      </div>
                      {actionError && <p className="text-xs text-[#f85149]">{actionError}</p>}
                    </div>
                  ) : selected.review_decision === "approved" ? (
                    <div className="flex flex-col gap-2 rounded-md border border-[#8957e533] bg-[#8957e51a] px-4 py-3 text-sm text-[#d2b8ff]">
                      <span className="flex items-center gap-2 font-semibold">
                        <PullRequestMergedIcon className="h-4 w-4" /> Pull request merged
                        {selected.review_rationale ? ` — ${selected.review_rationale}` : ""}
                      </span>
                      {onNavigate && (
                        <button
                          type="button"
                          onClick={() => onNavigate("pipeline")}
                          className="self-start text-xs font-medium text-[#58a6ff] hover:underline"
                        >
                          View build in Pipeline →
                        </button>
                      )}
                    </div>
                  ) : selected.review_decision === "rejected" ? (
                    <div className="rounded-md border border-[#da363333] bg-[#3c1618] px-4 py-3 text-sm text-[#ffb3ab]">
                      Changes requested{selected.feedback_notes ? `: ${selected.feedback_notes}` : ""} — the
                      agent will revise and open a new pull request.
                    </div>
                  ) : awaitingReview ? (
                    <div className="flex flex-col gap-3">
                      <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
                        <button
                          type="button"
                          onClick={approve}
                          disabled={isSubmitting}
                          className="inline-flex items-center justify-center gap-2 rounded-md bg-[#238636] px-4 py-2 text-sm font-semibold text-white transition hover:bg-[#2ea043] disabled:opacity-50"
                        >
                          <PullRequestMergedIcon className="h-4 w-4" />
                          Merge pull request
                        </button>
                        <span className="text-xs text-[#8b949e]">
                          {reviewerName.trim()
                            ? `Merging as ${reviewerName.trim()} — this triggers the build immediately.`
                            : "Merging triggers the build immediately."}
                        </span>
                      </div>
                      <div className="flex flex-col gap-2 border-t border-[#21262d] pt-3">
                        <textarea
                          value={rejectDraft}
                          onChange={(event) => setRejectDraft(event.target.value)}
                          placeholder="Leave a review comment: what needs to change before this can merge?"
                          rows={3}
                          className="rounded-md border border-[#30363d] bg-[#0d1117] px-3 py-2 text-sm text-[#c9d1d9] placeholder:text-[#484f58] focus:border-[#58a6ff] focus:outline-none"
                        />
                        <button
                          type="button"
                          onClick={reject}
                          disabled={isSubmitting || !rejectDraft.trim()}
                          className="inline-flex w-fit items-center gap-2 rounded-md border border-[#f85149]/40 bg-transparent px-4 py-2 text-sm font-semibold text-[#f85149] transition hover:bg-[#f85149]/10 disabled:opacity-50"
                        >
                          Request changes
                        </button>
                      </div>
                      {actionError && <p className="text-xs text-[#f85149]">{actionError}</p>}
                    </div>
                  ) : (
                    <p className="text-xs text-[#8b949e]">
                      Incident is at &ldquo;{selected.incident_status}&rdquo; — not awaiting review.
                    </p>
                  )}
                </div>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};

export default PullRequestsPage;
