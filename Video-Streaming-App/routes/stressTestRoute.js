import express from "express";
import { runScenario, SCENARIO_NAMES } from "../lib/stressTest.js";
import { logger } from "../logger.js";

const stressTestRoute = express.Router();

export const handleStressTestRun = async (req, res) => {
  const { scenario, durationSeconds, concurrency } = req.body || {};

  if (!SCENARIO_NAMES.includes(scenario)) {
    return res.status(400).json({
      error: `scenario must be one of: ${SCENARIO_NAMES.join(", ")}`,
    });
  }

  try {
    const summary = await runScenario({ scenario, durationSeconds, concurrency });
    logger.info(
      `Stress test (${summary.label}) complete: ${summary.requests} requests, ` +
        `${(summary.errorRate * 100).toFixed(1)}% errors, incident_reported=${summary.incidentReported}`
    );
    res.status(200).json(summary);
  } catch (err) {
    logger.error(`Stress test failed: ${err.message}`, { trace: err.stack });
    res.status(500).json({ error: "Stress test run failed" });
  }
};

// `/dev/`-prefixed as a non-production trigger endpoint — this is a
// stress-testing tool for demoing/exercising the incident pipeline, not a
// production API.
stressTestRoute.post("/dev/stress-test/run", handleStressTestRun);

export default stressTestRoute;
