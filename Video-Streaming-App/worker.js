import dotenv from "dotenv";
import axios from "axios";
import { Worker } from "bullmq";
import { fallbackQueueJobs, isRedisAvailable, redisConnection } from "./transcodingQueue.js";

dotenv.config();

const triggerTranscoding = async (videoId, filename) => {
  const owner = "Musabhaqqani";
  const repo = "Video-Streaming-App";
  const token = process.env.GITHUB_TOKEN;
  try {
    await axios.post(
      `https://api.github.com/repos/${owner}/${repo}/dispatches`,
      {
        event_type: "start_transcode", // Matches the 'types' in your YAML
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
    console.error("Webhook Failed:", err.response?.data || err.message);
    throw new Error(err.response?.data?.message || err.message);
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