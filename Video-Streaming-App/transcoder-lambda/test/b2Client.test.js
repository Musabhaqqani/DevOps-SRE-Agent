import { test } from "node:test";
import assert from "node:assert/strict";
import { uploadFileWithRetry } from "../lib/b2Client.js";

// Regression test: a real transient B2-side 500 ("internal_error", B2's
// own incident id) failed an entire ~5-minute transcode run on the first
// attempt, because axios-retry (bundled inside backblaze-b2's own client)
// only retries idempotent HTTP methods by default — B2 uploads are POST,
// so it silently never retried. uploadFileWithRetry is the explicit fix.

function fakeB2({ failTimes }) {
  let calls = 0;
  return {
    getUploadUrl: async () => ({ data: { uploadUrl: "https://fake/upload", authorizationToken: "tok" } }),
    uploadFile: async () => {
      calls += 1;
      if (calls <= failTimes) {
        const err = new Error("Request failed with status code 500");
        err.response = { status: 500, data: { code: "internal_error", message: "incident id fake" } };
        throw err;
      }
    },
    _calls: () => calls,
  };
}

test("uploadFileWithRetry succeeds immediately when the first attempt succeeds", async () => {
  const b2 = fakeB2({ failTimes: 0 });

  await uploadFileWithRetry(b2, { bucketId: "b", fileName: "f", data: Buffer.from("x") }, { retryDelayMs: 1 });

  assert.equal(b2._calls(), 1);
});

test("uploadFileWithRetry retries a transient failure and succeeds on the second attempt", async () => {
  const b2 = fakeB2({ failTimes: 1 });

  await uploadFileWithRetry(b2, { bucketId: "b", fileName: "f", data: Buffer.from("x") }, { retryDelayMs: 1 });

  assert.equal(b2._calls(), 2);
});

test("uploadFileWithRetry requests a fresh upload URL on every attempt, not just the first", async () => {
  const b2 = fakeB2({ failTimes: 1 });
  let uploadUrlCalls = 0;
  const originalGetUploadUrl = b2.getUploadUrl;
  b2.getUploadUrl = async (...args) => {
    uploadUrlCalls += 1;
    return originalGetUploadUrl(...args);
  };

  await uploadFileWithRetry(b2, { bucketId: "b", fileName: "f", data: Buffer.from("x") }, { retryDelayMs: 1 });

  assert.equal(uploadUrlCalls, 2);
});

test("uploadFileWithRetry throws the last error after exhausting all attempts", async () => {
  const b2 = fakeB2({ failTimes: 10 });

  await assert.rejects(
    () => uploadFileWithRetry(b2, { bucketId: "b", fileName: "f", data: Buffer.from("x") }, { maxAttempts: 3, retryDelayMs: 1 }),
    /500/
  );
  assert.equal(b2._calls(), 3);
});
