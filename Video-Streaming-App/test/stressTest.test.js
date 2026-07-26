import { test } from "node:test";
import assert from "node:assert/strict";
import { handleStressTestRun } from "../routes/stressTestRoute.js";
import { SCENARIO_NAMES } from "../lib/stressTest.js";

function mockRes() {
  const res = {
    statusCode: null,
    body: null,
    status(code) {
      this.statusCode = code;
      return this;
    },
    json(payload) {
      this.body = payload;
      return this;
    },
  };
  return res;
}

test("rejects an unknown scenario without running any load", async () => {
  const req = { body: { scenario: "not-a-real-scenario" } };
  const res = mockRes();

  await handleStressTestRun(req, res);

  assert.equal(res.statusCode, 400);
  assert.match(res.body.error, /scenario must be one of/);
});

test("SCENARIO_NAMES exposes exactly the four documented fault types", () => {
  assert.deepEqual([...SCENARIO_NAMES].sort(), ["cpu", "error", "latency", "memory"]);
});
