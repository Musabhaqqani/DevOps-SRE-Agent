import crypto from "node:crypto";

// Generic HMAC-SHA256 hex-digest signer, shared by every caller that signs
// an outgoing request body with a pre-shared secret: reportIncident.js
// (SigNoz webhook alerts to agents-api) and worker.js (transcode-lambda
// trigger requests).
export function signPayload(bodyString, secret) {
  return crypto.createHmac("sha256", secret).update(bodyString).digest("hex");
}
