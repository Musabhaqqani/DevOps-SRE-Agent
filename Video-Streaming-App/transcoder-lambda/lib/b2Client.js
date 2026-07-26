import B2 from "backblaze-b2";
import fs from "node:fs/promises";
import path from "node:path";

export async function createB2Client({ applicationKeyId, applicationKey }) {
  const b2 = new B2({ applicationKeyId, applicationKey });
  await b2.authorize();
  return b2;
}

export async function downloadFromB2(b2, { bucketName, remotePath, localPath }) {
  const response = await b2.downloadFileByName({
    bucketName,
    fileName: remotePath,
    responseType: "arraybuffer",
  });
  await fs.mkdir(path.dirname(localPath), { recursive: true });
  await fs.writeFile(localPath, Buffer.from(response.data));
}

async function walkFiles(dir, baseDir = dir) {
  const entries = await fs.readdir(dir, { withFileTypes: true });
  const files = [];
  for (const entry of entries) {
    const fullPath = path.join(dir, entry.name);
    if (entry.isDirectory()) {
      files.push(...(await walkFiles(fullPath, baseDir)));
    } else {
      files.push({ fullPath, relativePath: path.relative(baseDir, fullPath) });
    }
  }
  return files;
}

const UPLOAD_MAX_ATTEMPTS = 3;
const UPLOAD_RETRY_DELAY_MS = 2000;

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

// B2 upload calls are POST requests, so the axios-retry instance bundled
// inside the backblaze-b2 package's own client never retries them (its
// default retryCondition only covers idempotent methods — GET/HEAD/PUT/
// DELETE). Confirmed in production: a transient B2-side 500
// ("internal_error", B2's own incident id) failed an entire ~5-minute
// transcode run on the first attempt with no retry at all. B2's own
// upload protocol is explicitly designed to be retried by requesting a
// fresh upload URL/auth token each attempt (a stale one can itself cause
// failures), which is what this does — not just resending the same
// request.
export async function uploadFileWithRetry(
  b2,
  { bucketId, fileName, data },
  { maxAttempts = UPLOAD_MAX_ATTEMPTS, retryDelayMs = UPLOAD_RETRY_DELAY_MS } = {}
) {
  let lastError;
  for (let attempt = 1; attempt <= maxAttempts; attempt++) {
    try {
      const { data: uploadUrlData } = await b2.getUploadUrl({ bucketId });
      await b2.uploadFile({
        uploadUrl: uploadUrlData.uploadUrl,
        uploadAuthToken: uploadUrlData.authorizationToken,
        fileName,
        data,
      });
      return;
    } catch (err) {
      lastError = err;
      if (attempt < maxAttempts) {
        await sleep(retryDelayMs * attempt);
      }
    }
  }
  throw lastError;
}

// backblaze-b2's SDK has no `sync` helper (unlike the `b2` CLI
// .github/workflows/transcode.yml used) — this replaces `b2 sync ./output
// b2://bucket/videos/<id>/` with a per-file getUploadUrl+uploadFile loop.
export async function uploadDirectoryToB2(b2, { bucketId, localDir, remotePrefix }) {
  const files = await walkFiles(localDir);

  for (const file of files) {
    const data = await fs.readFile(file.fullPath);
    const remoteFileName = `${remotePrefix}${file.relativePath.split(path.sep).join("/")}`;
    await uploadFileWithRetry(b2, { bucketId, fileName: remoteFileName, data });
  }
}

export async function deleteFromB2(b2, { bucketId, remotePath }) {
  const { data } = await b2.listFileNames({
    bucketId,
    startFileName: remotePath,
    maxFileCount: 1,
    prefix: remotePath,
  });

  const match = data.files.find((file) => file.fileName === remotePath);
  if (!match) return; // already gone — nothing to clean up

  await b2.deleteFileVersion({ fileId: match.fileId, fileName: remotePath });
}
