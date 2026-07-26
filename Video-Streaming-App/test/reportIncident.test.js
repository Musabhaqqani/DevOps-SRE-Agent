import { test } from "node:test";
import assert from "node:assert/strict";
import crypto from "node:crypto";
import { reportIncident, signSignozPayload } from "../lib/reportIncident.js";

test("signSignozPayload produces the same HMAC-SHA256 hex digest webhook.py's verify_signature expects", () => {
  const secret = "local-dev-signoz-secret";
  const body = JSON.stringify({ hello: "world" });

  const signature = signSignozPayload(body, secret);
  const expected = crypto.createHmac("sha256", secret).update(body).digest("hex");

  assert.equal(signature, expected);
  assert.match(signature, /^[0-9a-f]{64}$/);
});

test("reportIncident pushes real log evidence then fires a signed webhook alert, in that order", async () => {
  process.env.SIGNOZ_API_URL = "http://fake-signoz.test";
  process.env.AGENTS_API_URL = "http://agents-api.test";
  process.env.SIGNOZ_WEBHOOK_SECRET = "local-dev-signoz-secret";

  const calls = [];
  const originalFetch = global.fetch;
  global.fetch = async (url, options) => {
    calls.push({ url, options });
    return {
      ok: true,
      status: 202,
      text: async () => "",
      json: async () => ({ incident_id: "incident-123", deduplicated: false }),
    };
  };

  try {
    const error = new Error("The \"path\" argument must be of type string. Received undefined");
    error.stack = `${error.message}\n    at file:///app/routes/authorizeRoute.js:62:34`;

    const result = await reportIncident(error);

    assert.deepEqual(result, { incident_id: "incident-123", deduplicated: false });
    assert.equal(calls.length, 2);
    assert.equal(calls[0].url, "http://fake-signoz.test/api/v1/logs");
    const logBody = JSON.parse(calls[0].options.body);
    assert.equal(logBody.service, "video-streaming-app-backend");
    assert.equal(logBody.message, error.message);
    assert.equal(logBody.trace, error.stack);

    assert.equal(calls[1].url, "http://agents-api.test/webhooks/signoz");
    const alertBody = JSON.parse(calls[1].options.body);
    assert.deepEqual(alertBody.alert_rule_tags, ["code-related"]);
    assert.equal(alertBody.service, "video-streaming-app-backend");
    assert.equal(alertBody.raw.trace, error.stack);

    const signature = calls[1].options.headers["X-Signoz-Signature"];
    const expected = crypto
      .createHmac("sha256", "local-dev-signoz-secret")
      .update(calls[1].options.body)
      .digest("hex");
    assert.equal(signature, expected);
  } finally {
    global.fetch = originalFetch;
    delete process.env.SIGNOZ_API_URL;
    delete process.env.AGENTS_API_URL;
    delete process.env.SIGNOZ_WEBHOOK_SECRET;
  }
});

test("reportIncident never throws when agents-api/fake-signoz are unreachable", async () => {
  process.env.SIGNOZ_API_URL = "http://fake-signoz.test";
  process.env.AGENTS_API_URL = "http://agents-api.test";
  process.env.SIGNOZ_WEBHOOK_SECRET = "local-dev-signoz-secret";

  const originalFetch = global.fetch;
  global.fetch = async () => {
    throw new Error("connection refused");
  };

  try {
    await assert.doesNotReject(() => reportIncident(new Error("boom")));
  } finally {
    global.fetch = originalFetch;
    delete process.env.SIGNOZ_API_URL;
    delete process.env.AGENTS_API_URL;
    delete process.env.SIGNOZ_WEBHOOK_SECRET;
  }
});
