import { test } from "node:test";
import assert from "node:assert/strict";
import crypto from "node:crypto";
import { computeSignature, verifySignature } from "../lib/verifySignature.js";

test("computeSignature produces the same HMAC-SHA256 hex digest worker.js's signPayload produces", () => {
  const secret = "local-dev-transcode-secret";
  const body = JSON.stringify({ videoId: "abc", filename: "clip.mp4" });

  const signature = computeSignature(body, secret);
  const expected = crypto.createHmac("sha256", secret).update(body).digest("hex");

  assert.equal(signature, expected);
  assert.match(signature, /^[0-9a-f]{64}$/);
});

test("verifySignature accepts a correctly-signed body", () => {
  const secret = "local-dev-transcode-secret";
  const body = JSON.stringify({ videoId: "abc", filename: "clip.mp4" });
  const signature = computeSignature(body, secret);

  assert.equal(verifySignature(body, signature, secret), true);
});

test("verifySignature rejects a mismatched signature", () => {
  const secret = "local-dev-transcode-secret";
  const body = JSON.stringify({ videoId: "abc", filename: "clip.mp4" });
  const wrongSignature = computeSignature(body, "a-different-secret");

  assert.equal(verifySignature(body, wrongSignature, secret), false);
});

test("verifySignature rejects a tampered body even with a validly-formed signature", () => {
  const secret = "local-dev-transcode-secret";
  const originalBody = JSON.stringify({ videoId: "abc", filename: "clip.mp4" });
  const signature = computeSignature(originalBody, secret);
  const tamperedBody = JSON.stringify({ videoId: "abc", filename: "different.mp4" });

  assert.equal(verifySignature(tamperedBody, signature, secret), false);
});

test("verifySignature rejects when the signature header is missing", () => {
  const secret = "local-dev-transcode-secret";
  const body = JSON.stringify({ videoId: "abc" });

  assert.equal(verifySignature(body, undefined, secret), false);
  assert.equal(verifySignature(body, "", secret), false);
});

test("verifySignature rejects a signature of the wrong length instead of throwing", () => {
  const secret = "local-dev-transcode-secret";
  const body = JSON.stringify({ videoId: "abc" });

  assert.equal(verifySignature(body, "deadbeef", secret), false);
});
