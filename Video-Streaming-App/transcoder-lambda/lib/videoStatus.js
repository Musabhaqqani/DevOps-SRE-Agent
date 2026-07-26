// Direct-to-Neon status writes — same statements authorizeRoute.js's
// POST /updateVideoStatus already runs, just called in-process instead of
// over an HTTP+ngrok callback (see infra/README.md's transcoder-lambda
// section for why: Neon is already a public, cloud-reachable DB — no
// tunnel needed to reach a locally-running backend).
export const PIPELINE_STAGES = ["downloading", "transcoding", "uploading_output", "finalizing", "ready"];

export async function markStatus(sql, videoId, status) {
  if (!PIPELINE_STAGES.includes(status)) {
    throw new Error(`Unknown transcode pipeline status "${status}"`);
  }
  await sql`
    UPDATE videos
    SET status = ${status}, last_stage = ${status}, error_message = NULL, updated_at = now()
    WHERE id = ${videoId}
  `;
}

export async function markFailed(sql, videoId, message) {
  await sql`
    UPDATE videos
    SET status = 'failed', error_message = ${message}, updated_at = now()
    WHERE id = ${videoId}
  `;
}
