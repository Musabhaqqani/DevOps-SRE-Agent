import { neon } from "@neondatabase/serverless";
import { loadSecrets } from "./lib/secrets.js";
import { createB2Client, downloadFromB2, uploadDirectoryToB2, deleteFromB2 } from "./lib/b2Client.js";
import { runFfmpegHls } from "./lib/transcode.js";
import { processTranscodeRequest } from "./lib/processTranscodeRequest.js";

// Invoked via the standard lambda:InvokeFunction API (worker.js), not a
// Function URL — this account has an undocumented restriction on Function
// URL invocations from assumed-role sessions (see infra/README.md's
// troubleshooting note), so worker.js constructs the same
// {body, headers} event shape a Function URL would have produced and
// sends it as the raw Invoke payload instead. Keeps this handler
// completely unaware of which invocation path was used.
export const handler = async (event) => {
  const secrets = await loadSecrets();
  const bodyString = event.body || "";
  const providedSignature = event.headers?.["x-transcode-signature"];

  const sql = neon(secrets.databaseUrl);
  const b2 = await createB2Client({
    applicationKeyId: secrets.b2ApplicationKeyId,
    applicationKey: secrets.b2ApplicationKey,
  });

  return processTranscodeRequest({
    bodyString,
    providedSignature,
    secret: secrets.transcodeTriggerSecret,
    sql,
    b2,
    bucketId: process.env.B2_BUCKET_ID,
    bucketName: process.env.B2_BUCKET_NAME,
    workDirRoot: "/tmp",
    downloadFromB2,
    uploadDirectoryToB2,
    deleteFromB2,
    runFfmpegHls,
  });
};
