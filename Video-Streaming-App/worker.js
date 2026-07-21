import dotenv from "dotenv";
import axios from "axios";
import { Worker } from "bullmq";
import { neon } from "@neondatabase/serverless";
import { fallbackQueueJobs, isRedisAvailable, redisConnection } from "./transcodingQueue.js";

dotenv.config();

const client = neon(process.env.DATABASE_URL);

const markVideoFailed = async (videoId, message) => {
  try {
    await client`UPDATE videos SET status = 'failed', error_message = ${message}, updated_at = now() WHERE id = ${videoId}`;
  } catch (dbErr) {
    console.error(`[Worker] Could not record failure for video ${videoId}:`, dbErr.message);
  }
};

const triggerTranscoding = async (videoId, filename) => {
  const owner = process.env.GITHUB_OWNER;
  const repo = process.env.GITHUB_REPO
  const token = process.env.GITHUB_TOKEN;

  if (!token) {
    console.warn(`[Worker] GitHub token is missing. Skipping dispatch for video ${filename}.`);
    await markVideoFailed(videoId, "Transcoding worker is not configured with a GitHub token.");
    return;
  }

  try {
    await client`UPDATE videos SET status = 'dispatched', last_stage = 'dispatched', updated_at = now() WHERE id = ${videoId}`;

    await axios.post(
      `https://api.github.com/repos/${owner}/${repo}/dispatches`,
      {
        event_type: "start_transcode",
        client_payload: {
          videoId: videoId,
          filename: filename,
          bucketId: process.env.BUCKET_ID,
        },
      },
      {
        headers: {
          Authorization: `Bearer ${token}`,
          Accept: "application/vnd.github.v3+json",
        },
      },
    );
    console.log("GitHub Action Triggered!");
  } catch (err) {
    const details = err.response?.data || { message: err.message };
    console.error("Webhook Failed:", details);
    console.warn(`[Worker] Dispatch failed for video ${filename}. The job will be marked as handled without crashing the queue.`);
    await markVideoFailed(videoId, details.message || "Failed to dispatch the transcoding job.");
  }
};

let transcodeWorker = null;

if (isRedisAvailable) {
  transcodeWorker = new Worker(
    "video-transcoding",
    async (job) => {
      const { videoId, filename } = job.data;
      console.log(`[Worker] Processing job ${job.id} for Video: ${filename} (ID: ${videoId})`);

      await triggerTranscoding(videoId, filename);
    },
    {
      connection: redisConnection,
      concurrency: 2,
    }
  );

  transcodeWorker.on("completed", (job) => {
    console.log(`[Worker] Job ${job.id} completed successfully!`);
  });

  transcodeWorker.on("failed", (job, err) => {
    console.error(`[Worker] Job ${job?.id} failed: ${err.message}`);
  });
} else {
  console.warn("[Worker] Redis is unavailable, so the background worker is disabled. Jobs will be processed as they are queued.");

  const processFallbackJobs = async () => {
    if (fallbackQueueJobs.length === 0) {
      return;
    }

    const job = fallbackQueueJobs.shift();
    if (!job) {
      return;
    }

    const { videoId, filename } = job.data;
    console.log(`[Worker] Processing queued job ${job.id} for Video: ${filename} (ID: ${videoId})`);

    await triggerTranscoding(videoId, filename);
  };

  setInterval(() => {
    processFallbackJobs().catch((error) => {
      console.error("[Worker] Failed to process fallback job:", error);
    });
  }, 1000);
}

export default transcodeWorker;