import React from "react";
import { FilmIcon, PlayCircleIcon } from "./icons";
import { formatRelativeTime } from "../lib/pipeline";

const VideoCard = ({ video, isSelected, onSelect }) => {
  return (
    <button
      type="button"
      onClick={() => onSelect(video.id)}
      className={`group flex w-full flex-col overflow-hidden rounded-2xl border text-left transition-all ${
        isSelected
          ? "border-cyan-400/50 bg-cyan-500/[0.06] ring-1 ring-cyan-400/30"
          : "border-white/10 bg-slate-900/60 hover:border-white/20 hover:bg-slate-900"
      }`}
    >
      <div className="relative flex aspect-video items-center justify-center overflow-hidden bg-gradient-to-br from-slate-800 via-slate-900 to-slate-950">
        <FilmIcon className="h-8 w-8 text-slate-700" />
        <span
          className={`absolute inset-0 flex items-center justify-center bg-slate-950/0 transition-colors ${
            isSelected ? "bg-slate-950/20" : "group-hover:bg-slate-950/30"
          }`}
        >
          <PlayCircleIcon
            className={`h-10 w-10 transition-opacity ${isSelected ? "text-cyan-300 opacity-100" : "text-white opacity-0 group-hover:opacity-90"}`}
          />
        </span>
        {isSelected && (
          <span className="absolute left-2.5 top-2.5 rounded-full bg-cyan-500/90 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-slate-950">
            Now previewing
          </span>
        )}
      </div>
      <div className="flex-1 p-3.5">
        <p className="truncate text-sm font-medium text-white">{video.title || video.original_file_name || `Video #${video.id}`}</p>
        <div className="mt-1 flex items-center justify-between gap-2">
          <span className="truncate text-xs text-slate-500">{video.original_file_name || "Uploaded asset"}</span>
          <span className="shrink-0 text-xs text-slate-500">{formatRelativeTime(video.created_at)}</span>
        </div>
      </div>
    </button>
  );
};

export default VideoCard;
