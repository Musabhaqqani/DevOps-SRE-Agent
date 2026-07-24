import { transcodingQueue } from "./transcodingQueue.js";
import { logger } from "./logger.js";

export const recoverOrphanedJobs = async (client) => {
  try {
    logger.info("Checking database for stuck or orphaned processing jobs...");
    const stuckVideos = await client`
      SELECT id, original_file_name
      FROM videos
      WHERE status = 'processing'
    `;

    if (stuckVideos.length === 0) {
      logger.info("No stuck jobs found. System is clean.");
      return;
    }

    logger.info(
      `Found ${stuckVideos.length} stuck jobs. Re-queuing them now...`,
    );

    for (const video of stuckVideos) {
      const jobId = `recovery-${video.id}`;
      const existingJob = await transcodingQueue.getJob(jobId);

      if (existingJob) {
        logger.info(
          `Job ${jobId} found sitting in Redis cache. Evicting old state...`,
        );
        await existingJob.remove();
      }

      await transcodingQueue.add(
        "github-dispatch-action",
        {
          videoId: video.id,
          filename: video.original_file_name,
        },
        {
          jobId: `recovery-${video.id}`,
        },
      );
      logger.info(
        `Re-queued Video ID: ${video.id} (${video.original_file_name})`,
      );
    }

    logger.info("Recovery check complete.");
  } catch (err) {
    logger.error(`Failed to run job recovery on startup: ${err.message}`, { trace: err.stack });
  }
};
