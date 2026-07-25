import os from "node:os";
import crypto from "node:crypto";
import { reportIncident } from "./reportIncident.js";

// Real load against the app's own already-mounted routes (routes/authorizeRoute.js)
// — an external load generator, not a synthetic CPU-burn/memory-balloon endpoint.
// Self-directed: node-backend calls its own :8000 over the real HTTP stack, same as
// any other client would.
const TARGET_URL = process.env.STRESS_TEST_TARGET_URL || "http://localhost:8000";

const MIN_DURATION_SECONDS = 1;
const MAX_DURATION_SECONDS = 30;
const MIN_CONCURRENCY = 1;
const MAX_CONCURRENCY = 50;

function randomMalformedId() {
  return `not-a-real-id-${Math.random().toString(36).slice(2)}`;
}

function randomNonexistentUuid() {
  return crypto.randomUUID();
}

// Each scenario hits real, already-mounted API routes — no fault-injection
// endpoints of their own — and defines the threshold that, once breached by
// the run's real aggregate metrics, is worth reporting as a genuine incident.
const SCENARIOS = {
  cpu: {
    label: "CPU spike",
    // DB query + B2 auth per request; bursting concurrency against both
    // drives real CPU/IO load on node-backend.
    requests: () => [
      { method: "GET", path: "/api/v1/getDashboardData" },
      { method: "GET", path: "/api/v1/getAllUploads" },
    ],
    errorRateThreshold: 0.3,
  },
  memory: {
    label: "Memory exhaustion",
    // Largest JSON payload of any mounted route (LIMIT 200, one B2 signed
    // URL per row) — sustained concurrency grows per-request buffers.
    requests: () => [{ method: "GET", path: "/api/v1/getAllUploads" }],
    errorRateThreshold: 0.3,
  },
  latency: {
    label: "Latency injection",
    // DB insert + B2 getUploadUrl per request — ramping concurrency beyond
    // DB/B2 capacity induces real request queuing. Side effect: each request
    // inserts a row into `videos` with a "stress-test" title, so runs are
    // identifiable/cleanable afterwards.
    requests: () => [
      {
        method: "GET",
        path: `/api/v1/getSignedUrl?title=stress-test&filename=stress-test-${Date.now()}-${Math.random()
          .toString(36)
          .slice(2)}.mp4`,
      },
    ],
    p95ThresholdMs: 2000,
  },
  error: {
    label: "Error injection",
    // Deliberately invalid/nonexistent ids against a real DB-backed route —
    // malformed ids trip a real Postgres type error (500), well-formed but
    // nonexistent UUIDs trip a real 404. Both are genuine non-2xx responses,
    // not fabricated ones.
    requests: () => [
      { method: "GET", path: `/api/v1/video-status/${randomMalformedId()}` },
      { method: "GET", path: `/api/v1/video-status/${randomNonexistentUuid()}` },
    ],
    errorRateThreshold: 0.5,
  },
};

export const SCENARIO_NAMES = Object.keys(SCENARIOS);

function pickRequest(scenario) {
  const options = scenario.requests();
  return options[Math.floor(Math.random() * options.length)];
}

function percentile(sortedValues, p) {
  if (sortedValues.length === 0) return 0;
  const index = Math.min(sortedValues.length - 1, Math.floor(p * sortedValues.length));
  return sortedValues[index];
}

function bytesToMb(bytes) {
  return Math.round((bytes / 1024 / 1024) * 10) / 10;
}

/**
 * Runs one stress-test scenario for `durationSeconds` at `concurrency`
 * parallel request loops against the app's own real routes, then evaluates
 * the real aggregate metrics against the scenario's threshold — on breach,
 * reports a genuine incident through the same real-time path a production
 * failure would use (reportIncident.js -> signed webhook -> agents-api).
 */
export async function runScenario({ scenario, durationSeconds = 10, concurrency = 20 } = {}) {
  const config = SCENARIOS[scenario];
  if (!config) {
    throw new Error(`Unknown stress-test scenario: ${scenario}`);
  }

  const clampedDuration = Math.min(
    Math.max(Number(durationSeconds) || MIN_DURATION_SECONDS, MIN_DURATION_SECONDS),
    MAX_DURATION_SECONDS
  );
  const clampedConcurrency = Math.min(
    Math.max(Number(concurrency) || MIN_CONCURRENCY, MIN_CONCURRENCY),
    MAX_CONCURRENCY
  );

  const startMemory = process.memoryUsage();
  const startLoadAvg = os.loadavg()[0];
  const deadline = Date.now() + clampedDuration * 1000;

  let requests = 0;
  let errors = 0;
  const latencies = [];

  async function worker() {
    while (Date.now() < deadline) {
      const target = pickRequest(config);
      const requestStartedAt = Date.now();
      requests += 1;
      try {
        const res = await fetch(`${TARGET_URL}${target.path}`, { method: target.method });
        await res.arrayBuffer().catch(() => {});
        latencies.push(Date.now() - requestStartedAt);
        if (!res.ok) errors += 1;
      } catch {
        latencies.push(Date.now() - requestStartedAt);
        errors += 1;
      }
    }
  }

  await Promise.all(Array.from({ length: clampedConcurrency }, () => worker()));

  const endMemory = process.memoryUsage();
  const endLoadAvg = os.loadavg()[0];
  const sortedLatencies = [...latencies].sort((a, b) => a - b);
  const errorRate = requests > 0 ? errors / requests : 0;
  const avgLatencyMs =
    latencies.length > 0 ? Math.round(latencies.reduce((sum, ms) => sum + ms, 0) / latencies.length) : 0;
  const p95LatencyMs = percentile(sortedLatencies, 0.95);

  const summary = {
    scenario,
    label: config.label,
    durationSeconds: clampedDuration,
    concurrency: clampedConcurrency,
    requests,
    errors,
    errorRate: Math.round(errorRate * 1000) / 1000,
    avgLatencyMs,
    p95LatencyMs,
    memory: {
      rssStartMb: bytesToMb(startMemory.rss),
      rssEndMb: bytesToMb(endMemory.rss),
      heapUsedStartMb: bytesToMb(startMemory.heapUsed),
      heapUsedEndMb: bytesToMb(endMemory.heapUsed),
    },
    loadAvg: { start: Math.round(startLoadAvg * 100) / 100, end: Math.round(endLoadAvg * 100) / 100 },
    incidentReported: false,
    incidentId: null,
  };

  const breachedErrorRate =
    config.errorRateThreshold !== undefined && errorRate > config.errorRateThreshold;
  const breachedLatency = config.p95ThresholdMs !== undefined && p95LatencyMs > config.p95ThresholdMs;

  if (breachedErrorRate || breachedLatency) {
    const detail = breachedErrorRate
      ? `error rate ${(errorRate * 100).toFixed(1)}% over ${requests} requests (threshold ${(
          config.errorRateThreshold * 100
        ).toFixed(0)}%)`
      : `p95 latency ${p95LatencyMs}ms over ${requests} requests (threshold ${config.p95ThresholdMs}ms)`;
    const incidentError = new Error(`Stress test (${config.label}): ${detail}`);
    const result = await reportIncident(incidentError, { alertRuleId: `stress-test-${scenario}` });
    if (result && result.incident_id) {
      summary.incidentReported = true;
      summary.incidentId = result.incident_id;
    }
  }

  return summary;
}
