import crypto from "node:crypto";

const SERVICE_NAME = "video-streaming-app-backend";

// Real-time counterpart to agents-service's manual "Simulate an incident"
// test trigger (POST /dev/simulate-incident): when a real request crashes,
// this reports it to the SRE agent pipeline as a genuine SigNoz-style alert
// (contracts/signoz-webhook.md), signed with the same shared secret
// app/api/webhook.py verifies — so RCA investigates a real, live failure,
// not only ever a manually-simulated one. Also pushes the same message/
// trace to fake-signoz's log store first, so the Log Agent's evidence
// gathering (which queries fake-signoz separately from the alert itself)
// sees the real failure too, not stale seeded data.
export function signSignozPayload(bodyString, secret) {
  return crypto.createHmac("sha256", secret).update(bodyString).digest("hex");
}

async function pushLogEvidence(error) {
  const signozApiUrl = process.env.SIGNOZ_API_URL;
  if (!signozApiUrl) return;

  try {
    await fetch(`${signozApiUrl}/api/v1/logs`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        timestamp: new Date().toISOString(),
        severity: "error",
        service: SERVICE_NAME,
        message: error.message,
        trace: error.stack,
      }),
    });
  } catch (pushError) {
    console.warn("Unable to push log evidence to fake-signoz", pushError.message);
  }
}

async function fireWebhookAlert(error, alertRuleId) {
  const agentsApiUrl = process.env.AGENTS_API_URL;
  const secret = process.env.SIGNOZ_WEBHOOK_SECRET;
  if (!agentsApiUrl || !secret) {
    console.warn(
      "AGENTS_API_URL/SIGNOZ_WEBHOOK_SECRET not set — skipping real-time incident report"
    );
    return;
  }

  const payload = {
    alert_rule_id: alertRuleId,
    alert_rule_tags: ["code-related"],
    service: SERVICE_NAME,
    severity: "critical",
    fired_at: new Date().toISOString(),
    raw: { message: error.message, trace: error.stack },
  };
  const body = JSON.stringify(payload);
  const signature = signSignozPayload(body, secret);

  try {
    const res = await fetch(`${agentsApiUrl}/webhooks/signoz`, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Signoz-Signature": signature },
      body,
    });
    if (!res.ok) {
      console.warn(
        "Incident report rejected by agents-api",
        res.status,
        await res.text().catch(() => "")
      );
    }
  } catch (fetchError) {
    console.warn("Unable to reach agents-api to report incident", fetchError.message);
  }
}

export async function reportIncident(error, { alertRuleId = "live-upload-error" } = {}) {
  await pushLogEvidence(error);
  await fireWebhookAlert(error, alertRuleId);
}
