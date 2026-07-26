import { execFile } from "node:child_process";
import fs from "node:fs/promises";
import path from "node:path";
import { promisify } from "node:util";
import ffmpeg from "@ffmpeg-installer/ffmpeg";

const execFileAsync = promisify(execFile);

// Same 3-rendition HLS ladder .github/workflows/transcode.yml used —
// unchanged so output quality/behavior doesn't regress with the move off
// GitHub Actions.
export function buildFfmpegArgs(inputPath, outputDir) {
  return [
    "-y",
    "-i", inputPath,
    "-map", "0:v", "-map", "0:a", "-s:v:0", "1920x1080", "-b:v:0", "5000k",
    "-map", "0:v", "-map", "0:a", "-s:v:1", "1280x720", "-b:v:1", "2800k",
    "-map", "0:v", "-map", "0:a", "-s:v:2", "640x360", "-b:v:2", "800k",
    "-var_stream_map", "v:0,a:0 v:1,a:1 v:2,a:2",
    "-master_pl_name", "master.m3u8",
    "-f", "hls", "-hls_time", "10", "-hls_list_size", "0",
    "-hls_segment_filename", path.join(outputDir, "v%v", "file%03d.ts"),
    path.join(outputDir, "v%v", "index.m3u8"),
  ];
}

export async function runFfmpegHls(inputPath, outputDir) {
  // ffmpeg's hls muxer doesn't create the v%v subdirectories itself.
  await Promise.all(
    ["v0", "v1", "v2"].map((dir) => fs.mkdir(path.join(outputDir, dir), { recursive: true }))
  );

  await execFileAsync(ffmpeg.path, buildFfmpegArgs(inputPath, outputDir), {
    maxBuffer: 1024 * 1024 * 50,
  });
}
