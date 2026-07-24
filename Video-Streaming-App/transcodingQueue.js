import { Queue } from "bullmq";
import IORedis from 'ioredis';
import dotenv from "dotenv";
import { logger } from "./logger.js";

dotenv.config();

const redisUrl = process.env.REDIS_URL || "redis://127.0.0.1:6379";
const fallbackJobs = [];

const createRedisConnection = async () => {
  const connection = new IORedis(redisUrl, {
    maxRetriesPerRequest: null,
    lazyConnect: true,
  });

  connection.on("error", () => {});

  try {
    await connection.connect();
    return connection;
  } catch (error) {
    logger.warn(`[Queue] Redis unavailable at ${redisUrl}. Falling back to an in-memory queue.`);
    if (typeof connection.disconnect === "function") {
      try {
        connection.disconnect();
      } catch (disconnectError) {
        logger.warn(`[Queue] Could not close the Redis connection cleanly: ${disconnectError.message}`);
      }
    }
    return null;
  }
};

export let redisConnection = null;

redisConnection = await createRedisConnection();

const fallbackQueue = {
  add: async (name, data, options = {}) => {
    const jobId = options.jobId || `memory-${Date.now()}-${fallbackJobs.length + 1}`;
    const job = { id: jobId, name, data, opts: options, status: "queued" };
    fallbackJobs.push(job);
    return job;
  },
  getJob: async (jobId) => fallbackJobs.find((job) => job.id === jobId) || null,
  close: async () => {},
};

export const transcodingQueue = redisConnection
  ? new Queue("video-transcoding", {
      connection: redisConnection,
      defaultJobOptions: {
        attempts: 3,
        backoff: {
          type: "exponential",
          delay: 5000,
        },
        removeOnComplete: true,
        removeOnFail: false,
      },
    })
  : fallbackQueue;

export const fallbackQueueJobs = fallbackJobs;
export const isRedisAvailable = Boolean(redisConnection);