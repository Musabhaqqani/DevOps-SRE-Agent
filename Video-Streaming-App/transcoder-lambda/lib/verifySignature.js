import crypto from "node:crypto";

// Own, local copy rather than importing Video-Streaming-App/lib/signPayload.js:
// this Lambda ships as an independent container image (Docker build context
// is this directory only) with its own package.json, so it can't reach
// outside its own tree the way the two callers inside the main app can
// share a file.
export function computeSignature(bodyString, secret) {
  return crypto.createHmac("sha256", secret).update(bodyString).digest("hex");
}

// The Function URL has authorization_type = NONE (see infra/modules/
// transcoder-lambda) — this signature check is the endpoint's actual
// security boundary, mirroring agents-service/app/api/webhook.py's
// verify_signature() for the SigNoz webhook.
export function verifySignature(bodyString, providedSignatureHex, secret) {
  if (!providedSignatureHex || !secret) return false;

  const expectedHex = computeSignature(bodyString, secret);
  const expected = Buffer.from(expectedHex, "hex");
  const provided = Buffer.from(providedSignatureHex, "hex");

  if (expected.length !== provided.length) return false;
  return crypto.timingSafeEqual(expected, provided);
}
