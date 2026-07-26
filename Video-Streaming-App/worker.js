import dotenv from "dotenv";
import { Worker } from "bullmq";
import { neon } from "@neondatabase/serverless";
import { LambdaClient, InvokeCommand } from "@aws-sdk/client-lambda";
import { fallbackQueueJobs, isRedisAvailable, redisConnection } from "./transcodingQueue.js";
import { logger } from "./logger.js";
import { signPayload } from "./lib/signPayload.js";

dotenv.config();

const client = neon(process.env.DATABASE_URL);

// Dispatches via the standard lambda:InvokeFunction API, not a Function
// URL — this AWS account has an undocumented restriction rejecting
// Function URL invocations (both AuthType=NONE and AuthType=AWS_IAM) from
// assumed-role sessions specifically, confirmed by reproducing the same
// 403 with the task role's own real assumed-role credentials, tested
// directly against AWS from outside ECS entirely (ruling out the ECS
// runtime/network as a factor) — see infra/README.md's troubleshooting
// note for the full investigation. lambda:InvokeFunction is a much more
// standard, heavily-used API surface and isn't affected. On ECS, the
// LambdaClient resolves the task role's credentials automatically via the
// container credentials endpoint, same as any AWS SDK v3 client.
const lambdaClient = new LambdaClient({ region: process.env.AWS_REGION || "us-east-1" });

const markVideoFailed = async (videoId, message) => {
  try {
    await client`UPDATE videos SET status = 'failed', error_message = ${message}, updated_at = now() WHERE id = ${videoId}`;
  } catch (dbErr) {
    logger.error(`[Worker] Could not record failure for video ${videoId}: ${dbErr.message}`, { trace: dbErr.stack });
  }
};

// Fires the transcode job at the AWS Lambda function (infra/modules/
// transcoder-lambda) instead of dispatching a GitHub Actions workflow run.
// The Lambda writes its own status updates (downloading -> ... -> ready)
// directly to Neon, so this just needs to get the request there — same
// fire-and-forget shape as the old GitHub dispatch call.
//
// InvocationType "Event" (async) matches that fire-and-forget shape
// exactly: this call only confirms Lambda *accepted* the invocation, not
// that the handler succeeded — the Lambda's own status writes to Neon
// (and its CloudWatch logs) are the source of truth for the actual
// pipeline outcome, same as they already were with the Function URL
// approach.
const triggerTranscoding = async (videoId, filename) => {
  const functionName = process.env.TRANSCODE_LAMBDA_FUNCTION_NAME;
  const secret = process.env.TRANSCODE_TRIGGER_SECRET;

  if (!functionName || !secret) {
    logger.warn(`[Worker] TRANSCODE_LAMBDA_FUNCTION_NAME/TRANSCODE_TRIGGER_SECRET are missing. Skipping dispatch for video ${filename}.`);
    await markVideoFailed(videoId, "Transcoding worker is not configured with a transcode Lambda function name/secret.");
    return;
  }

  try {
    await client`UPDATE videos SET status = 'dispatched', last_stage = 'dispatched', updated_at = now() WHERE id = ${videoId}`;

    const body = JSON.stringify({ videoId, filename });
    const signature = signPayload(body, secret);
    // Same {body, headers} shape the Lambda handler already expects from
    // its Function-URL-invocation days — no handler changes needed.
    const payload = JSON.stringify({
      body,
      headers: { "x-transcode-signature": signature },
    });

    await lambdaClient.send(
      new InvokeCommand({
        FunctionName: functionName,
        InvocationType: "Event",
        Payload: Buffer.from(payload),
      })
    );
    logger.info("Transcode Lambda Triggered!");
  } catch (err) {
    logger.error(`Transcode dispatch failed: ${err.name}: ${err.message}`, { trace: err.stack });
    logger.warn(`[Worker] Dispatch failed for video ${filename}. The job will be marked as handled without crashing the queue.`);
    await markVideoFailed(videoId, err.message || "Failed to dispatch the transcoding job.");
  }
};

let transcodeWorker = null;

if (isRedisAvailable) {
  transcodeWorker = new Worker(
    "video-transcoding",
    async (job) => {
      const { videoId, filename } = job.data;
      logger.info(`[Worker] Processing job ${job.id} for Video: ${filename} (ID: ${videoId})`);

      await triggerTranscoding(videoId, filename);
    },
    {
      connection: redisConnection,
      concurrency: 2,
    }
  );

  transcodeWorker.on("completed", (job) => {
    logger.info(`[Worker] Job ${job.id} completed successfully!`);
  });

  transcodeWorker.on("failed", (job, err) => {
    logger.error(`[Worker] Job ${job?.id} failed: ${err.message}`, { trace: err.stack });
  });
} else {
  logger.warn("[Worker] Redis is unavailable, so the background worker is disabled. Jobs will be processed as they are queued.");

  const processFallbackJobs = async () => {
    if (fallbackQueueJobs.length === 0) {
      return;
    }

    const job = fallbackQueueJobs.shift();
    if (!job) {
      return;
    }

    const { videoId, filename } = job.data;
    logger.info(`[Worker] Processing queued job ${job.id} for Video: ${filename} (ID: ${videoId})`);

    await triggerTranscoding(videoId, filename);
  };

  setInterval(() => {
    processFallbackJobs().catch((error) => {
      logger.error(`[Worker] Failed to process fallback job: ${error.message}`, { trace: error.stack });
    });
  }, 1000);
}

export default transcodeWorker;