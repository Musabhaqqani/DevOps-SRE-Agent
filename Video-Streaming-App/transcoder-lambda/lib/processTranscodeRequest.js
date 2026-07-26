import fs from "node:fs/promises";
import path from "node:path";
import { verifySignature } from "./verifySignature.js";
import { markStatus, markFailed } from "./videoStatus.js";

// Orchestrates one transcode job. Dependencies (sql client, B2 client,
// ffmpeg runner) are injected so this can be unit-tested without a real
// Neon/B2/ffmpeg — index.mjs wires the real ones for actual invocations.
export async function processTranscodeRequest({
  bodyString,
  providedSignature,
  secret,
  sql,
  b2,
  bucketId,
  bucketName,
  workDirRoot,
  downloadFromB2,
  uploadDirectoryToB2,
  deleteFromB2,
  runFfmpegHls,
}) {
  if (!verifySignature(bodyString, providedSignature, secret)) {
    return { statusCode: 401, body: JSON.stringify({ error: "Invalid signature" }) };
  }

  let payload;
  try {
    payload = JSON.parse(bodyString);
  } catch {
    return { statusCode: 400, body: JSON.stringify({ error: "Invalid JSON body" }) };
  }

  const { videoId, filename } = payload;
  if (!videoId || !filename) {
    return { statusCode: 400, body: JSON.stringify({ error: "videoId and filename are required" }) };
  }

  const remotePath = `videos/${videoId}/${filename}`;
  const workDir = path.join(workDirRoot, videoId);
  const inputPath = path.join(workDir, filename);
  const outputDir = path.join(workDir, "output");

  try {
    await fs.mkdir(outputDir, { recursive: true });

    await markStatus(sql, videoId, "downloading");
    await downloadFromB2(b2, { bucketName, remotePath, localPath: inputPath });

    await markStatus(sql, videoId, "transcoding");
    await runFfmpegHls(inputPath, outputDir);

    await markStatus(sql, videoId, "uploading_output");
    await uploadDirectoryToB2(b2, { bucketId, localDir: outputDir, remotePrefix: `videos/${videoId}/` });

    await markStatus(sql, videoId, "finalizing");
    await deleteFromB2(b2, { bucketId, remotePath });

    await markStatus(sql, videoId, "ready");

    return { statusCode: 200, body: JSON.stringify({ success: true, videoId }) };
  } catch (err) {
    console.error(`Transcode failed for video ${videoId}:`, err);
    try {
      await markFailed(sql, videoId, err.message);
    } catch (dbErr) {
      console.error(`Could not record failure for video ${videoId}:`, dbErr);
    }
    return { statusCode: 500, body: JSON.stringify({ error: err.message }) };
  } finally {
    await fs.rm(workDir, { recursive: true, force: true }).catch(() => {});
  }
}
