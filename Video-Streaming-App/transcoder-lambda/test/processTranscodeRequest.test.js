import { test } from "node:test";
import assert from "node:assert/strict";
import os from "node:os";
import path from "node:path";
import fs from "node:fs/promises";
import crypto from "node:crypto";
import { processTranscodeRequest } from "../lib/processTranscodeRequest.js";

const SECRET = "local-dev-transcode-secret";

function sign(body) {
  return crypto.createHmac("sha256", SECRET).update(body).digest("hex");
}

// A minimal fake of the tagged-template `sql` client @neondatabase/serverless
// hands back, recording each UPDATE's status/videoId without a real Neon
// connection — same style test/reportIncident.test.js uses to fake `fetch`.
function fakeSql(calls) {
  return async (strings, ...values) => {
    calls.push({ text: strings.join("?"), values });
    return [];
  };
}

async function makeWorkDirRoot() {
  return fs.mkdtemp(path.join(os.tmpdir(), "transcoder-test-"));
}

test("processTranscodeRequest runs the full pipeline in order and writes each status transition", async () => {
  const body = JSON.stringify({ videoId: "vid-1", filename: "clip.mp4" });
  const sqlCalls = [];
  const stageOrder = [];
  const workDirRoot = await makeWorkDirRoot();

  const result = await processTranscodeRequest({
    bodyString: body,
    providedSignature: sign(body),
    secret: SECRET,
    sql: fakeSql(sqlCalls),
    b2: { fake: true },
    bucketId: "bucket-id",
    bucketName: "bucket-name",
    workDirRoot,
    downloadFromB2: async () => {
      stageOrder.push("download");
    },
    runFfmpegHls: async () => {
      stageOrder.push("transcode");
    },
    uploadDirectoryToB2: async () => {
      stageOrder.push("upload");
    },
    deleteFromB2: async () => {
      stageOrder.push("delete-raw");
    },
  });

  assert.equal(result.statusCode, 200);
  assert.deepEqual(JSON.parse(result.body), { success: true, videoId: "vid-1" });
  assert.deepEqual(stageOrder, ["download", "transcode", "upload", "delete-raw"]);

  const statuses = sqlCalls.map((call) => call.values[0]);
  assert.deepEqual(statuses, ["downloading", "transcoding", "uploading_output", "finalizing", "ready"]);
});

test("processTranscodeRequest rejects an unsigned request before touching B2/ffmpeg/DB", async () => {
  const body = JSON.stringify({ videoId: "vid-2", filename: "clip.mp4" });
  const sqlCalls = [];
  let touchedPipeline = false;
  const workDirRoot = await makeWorkDirRoot();

  const result = await processTranscodeRequest({
    bodyString: body,
    providedSignature: "not-a-real-signature-but-64-hex-chars-aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
    secret: SECRET,
    sql: fakeSql(sqlCalls),
    b2: {},
    bucketId: "bucket-id",
    bucketName: "bucket-name",
    workDirRoot,
    downloadFromB2: async () => {
      touchedPipeline = true;
    },
    runFfmpegHls: async () => {
      touchedPipeline = true;
    },
    uploadDirectoryToB2: async () => {
      touchedPipeline = true;
    },
    deleteFromB2: async () => {
      touchedPipeline = true;
    },
  });

  assert.equal(result.statusCode, 401);
  assert.equal(touchedPipeline, false);
  assert.equal(sqlCalls.length, 0);
});

test("processTranscodeRequest marks the video failed (not stuck) when a pipeline stage throws", async () => {
  const body = JSON.stringify({ videoId: "vid-3", filename: "clip.mp4" });
  const sqlCalls = [];
  const workDirRoot = await makeWorkDirRoot();

  const result = await processTranscodeRequest({
    bodyString: body,
    providedSignature: sign(body),
    secret: SECRET,
    sql: fakeSql(sqlCalls),
    b2: {},
    bucketId: "bucket-id",
    bucketName: "bucket-name",
    workDirRoot,
    downloadFromB2: async () => {},
    runFfmpegHls: async () => {
      throw new Error("ffmpeg exited with code 1");
    },
    uploadDirectoryToB2: async () => {},
    deleteFromB2: async () => {},
  });

  assert.equal(result.statusCode, 500);
  assert.match(JSON.parse(result.body).error, /ffmpeg exited with code 1/);

  // markStatus binds the status as a parameter; markFailed (mirroring
  // authorizeRoute.js's own /updateVideoStatus statement) writes the
  // literal 'failed' directly in the SQL text and binds the error message
  // instead — so the two call shapes are asserted differently.
  assert.equal(sqlCalls.length, 3);
  assert.deepEqual(sqlCalls.slice(0, 2).map((call) => call.values[0]), ["downloading", "transcoding"]);
  assert.match(sqlCalls[2].text, /status = 'failed'/);
  assert.equal(sqlCalls[2].values[0], "ffmpeg exited with code 1");
});

test("processTranscodeRequest rejects a body missing videoId/filename", async () => {
  const body = JSON.stringify({ filename: "clip.mp4" });
  const workDirRoot = await makeWorkDirRoot();

  const result = await processTranscodeRequest({
    bodyString: body,
    providedSignature: sign(body),
    secret: SECRET,
    sql: fakeSql([]),
    b2: {},
    bucketId: "bucket-id",
    bucketName: "bucket-name",
    workDirRoot,
    downloadFromB2: async () => {},
    runFfmpegHls: async () => {},
    uploadDirectoryToB2: async () => {},
    deleteFromB2: async () => {},
  });

  assert.equal(result.statusCode, 400);
});
