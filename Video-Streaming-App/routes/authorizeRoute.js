import B2 from "backblaze-b2";
import express from "express";
import multer from "multer";
import path from "path";
import dotenv from "dotenv";
import { neon } from "@neondatabase/serverless";
import axios from "axios";
import { transcodingQueue } from "../transcodingQueue.js";
import { logger } from "../logger.js";

dotenv.config();
const client = neon(process.env.DATABASE_URL);
const authorizeRoute = express.Router();
const upload = multer({
  storage: multer.memoryStorage(),
  limits: { fileSize: 100 * 1024 * 1024 },
});

const b2 = new B2({
  applicationKeyId: process.env.APPLICATION_KEY_ID,
  applicationKey: process.env.APPLICATION_KEY,
});

authorizeRoute.get("/getSignedUrl", async (req, res) => {
  try {
    await b2.authorize();
    let result;
    try {
      result = await client`
          INSERT INTO videos (title, original_file_name, status, last_stage)
          VALUES (${req.query.title}, ${req.query.filename}, 'pending', 'pending')
          RETURNING id
        `;
    } catch (err) {
      logger.error(`DB error: ${err.message}`, { trace: err.stack });
      return res
        .status(500)
        .json({ error: "Failed to insert record into database" });
    }
    const response = await b2.getUploadUrl({
      bucketId: process.env.BUCKET_ID,
    });
    const { uploadUrl, authorizationToken } = response.data;

    res.json({
      uploadUrl: uploadUrl,
      authorizationToken: authorizationToken,
      videoId: result[0].id,
    });
  } catch (err) {
    logger.error(`Failed to generate upload credentials: ${err.message}`, { trace: err.stack });
    res.status(500).json({ error: "Failed to generate upload credentials" });
  }
});

authorizeRoute.post("/upload", upload.single("file"), async (req, res) => {
  try {
    if (!req.file) {
      return res.status(400).json({ error: "No file was provided" });
    }

    const title = req.body.title || req.file.originalname;
    const filename = path.basename(req.file.originalname);

    await b2.authorize();

    const dbResult = await client`
      INSERT INTO videos (title, original_file_name, status, last_stage)
      VALUES (${title}, ${filename}, 'pending', 'pending')
      RETURNING id
    `;

    const videoId = dbResult[0].id;
    const uploadResponse = await b2.getUploadUrl({ bucketId: process.env.BUCKET_ID });
    const { uploadUrl, authorizationToken } = uploadResponse.data;
    const remoteFileName = `videos/${videoId}/${filename}`;

    await b2.uploadFile({
      uploadUrl,
      uploadAuthToken: authorizationToken,
      fileName: remoteFileName,
      data: req.file.buffer,
      mime: req.file.mimetype || "video/mp4",
    });

    const updateResult = await client`
      UPDATE videos
      SET status = 'queued', last_stage = 'queued', updated_at = now()
      WHERE id = ${videoId}
      RETURNING id, original_file_name
    `;

    await transcodingQueue.add("github-dispatch-action", {
      videoId: updateResult[0].id,
      filename: updateResult[0].original_file_name,
    });

    res.status(200).json({
      message: "Upload complete",
      videoId,
      fileName: filename,
    });
  } catch (err) {
    logger.error(`Upload failed: ${err.message}`, { trace: err.stack });
    res.status(500).json({ error: "Failed to upload file" });
  }
});

// Pipeline stages a video moves through, in order. The transcoder-lambda
// now writes these directly to the DB for its own run (see
// infra/README.md's "Video transcoding" section) — this endpoint still
// backs the legacy presigned-upload trigger path and manual retries, and
// stays the validation source of truth for that path's status values.
const PIPELINE_STAGES = [
  "pending",
  "queued",
  "dispatched",
  "downloading",
  "transcoding",
  "uploading_output",
  "finalizing",
  "ready",
];

authorizeRoute.post("/updateVideoStatus", async (req, res) => {
  try {
    const videoId = req.query.videoId;
    let status = req.query.status;
    const errorMessage = req.query.error || null;

    // Legacy trigger from the presigned-upload flow: the client finished the raw
    // upload directly to storage and is signalling that the job can be queued.
    if (status === "processing") {
      status = "queued";
    }

    if (status !== "failed" && !PIPELINE_STAGES.includes(status)) {
      return res.status(400).json({ error: `Unknown status "${status}"` });
    }

    let response;
    if (status === "failed") {
      // Keep last_stage untouched so the UI can still show how far the job got
      // before it failed, instead of losing that position.
      response = await client`
        UPDATE videos
        SET status = 'failed', error_message = ${errorMessage}, updated_at = now()
        WHERE id = ${videoId}
        RETURNING id, original_file_name`;
    } else {
      response = await client`
        UPDATE videos
        SET status = ${status}, last_stage = ${status}, error_message = NULL, updated_at = now()
        WHERE id = ${videoId}
        RETURNING id, original_file_name`;
    }

    if (response.length === 0) {
      return res.status(404).json({ error: "Video not found" });
    }

    logger.info(`Video ${videoId} is now ${status}`);
    if (status === "queued") {
      await transcodingQueue.add("github-dispatch-action", {
        videoId: response[0].id,
        filename: response[0].original_file_name,
      });
      logger.info("Request added to queue");
    }
    res.status(200).json({ success: "Status updated" });
  } catch (err) {
    logger.error(`Failed to change status: ${err.message}`, { trace: err.stack });
    res.status(500).json({ error: "Failed to change status" });
  }
});

authorizeRoute.get("/getStreamUrl/:videoId", async (req, res) => {
  const { videoId } = req.params;
  try {
    await b2.authorize();
    const authReponse = await b2.getDownloadAuthorization({
      bucketId: process.env.BUCKET_ID,
      fileNamePrefix: `videos/${videoId}/`,
      validDurationInSeconds: 3600,
    });
    const token = authReponse.data.authorizationToken;
    const masterUrl = `https://f005.backblazeb2.com/file/${process.env.BUCKET_NAME}/videos/${videoId}/master.m3u8?Authorization=${token}`;
    res.json({ streamUrl: masterUrl });
  } catch {
    res.status(500).json({ error: "Could not generate stream URL" });
  }
});

authorizeRoute.get("/getDashboardData", async (req, res) => {
  try {
    const videos = await client`
      SELECT id, title, original_file_name, status, created_at
      FROM videos
      WHERE status = 'ready'
      ORDER BY created_at DESC
    `;

    let token = null;

    try {
      await b2.authorize();
      const authResponse = await b2.getDownloadAuthorization({
        bucketId: process.env.BUCKET_ID,
        fileNamePrefix: `videos/`,
        validDurationInSeconds: 3600,
      });
      token = authResponse.data.authorizationToken;
    } catch (authError) {
      logger.warn("Could not generate B2 download authorization for dashboard data", {
        detail: JSON.stringify(authError.response?.data || authError.message),
      });
    }

    const videoUrls = videos.map((vid) => ({
      ...vid,
      streamUrl: token
        ? `https://f005.backblazeb2.com/file/${process.env.BUCKET_NAME}/videos/${vid.id}/master.m3u8?Authorization=${token}`
        : null,
    }));

    res.json(videoUrls);
  } catch (err) {
    logger.error(`Could not load dashboard data: ${err.message}`, { trace: err.stack });
    res.status(500).json({ error: "Could not load dashboard data" });
  }
});

authorizeRoute.get("/getAllUploads", async (req, res) => {
  try {
    const videos = await client`
      SELECT id, title, original_file_name, status, last_stage, error_message, created_at, updated_at
      FROM videos
      ORDER BY created_at DESC
      LIMIT 200
    `;

    let token = null;
    try {
      await b2.authorize();
      const authResponse = await b2.getDownloadAuthorization({
        bucketId: process.env.BUCKET_ID,
        fileNamePrefix: `videos/`,
        validDurationInSeconds: 3600,
      });
      token = authResponse.data.authorizationToken;
    } catch (authError) {
      logger.warn("Could not generate B2 download authorization for uploads feed", {
        detail: JSON.stringify(authError.response?.data || authError.message),
      });
    }

    const uploads = videos.map((vid) => ({
      ...vid,
      streamUrl:
        token && vid.status === "ready"
          ? `https://f005.backblazeb2.com/file/${process.env.BUCKET_NAME}/videos/${vid.id}/master.m3u8?Authorization=${token}`
          : null,
    }));

    res.json(uploads);
  } catch (err) {
    logger.error(`Could not load uploads feed: ${err.message}`, { trace: err.stack });
    res.status(500).json({ error: "Could not load uploads feed" });
  }
});

authorizeRoute.get("/video-status/:id", async (req, res) => {
  try {
    const video = await client`
      SELECT status, last_stage, error_message, updated_at FROM videos WHERE id = ${req.params.id}
    `;
    if (video.length > 0) {
      res.json(video[0]);
    } else {
      res.status(404).json({ error: "Not found" });
    }
  } catch (err) {
    res.status(500).json({ error: "Database error" });
  }
});

export default authorizeRoute;

// b2 bucket update vod-application allPrivate --cors-rules "$(cat corsRules.json)"
