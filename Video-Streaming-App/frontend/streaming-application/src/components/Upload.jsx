import React, { useRef, useState } from "react";
import { UploadCloudIcon, CheckCircleIcon, AlertCircleIcon } from "./icons";

const Upload = ({ onUploadComplete }) => {
  const inputRef = useRef(null);
  const [isUploading, setIsUploading] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [selectedFile, setSelectedFile] = useState(null);
  const [isDragActive, setIsDragActive] = useState(false);
  const [message, setMessage] = useState({
    type: "info",
    text: "Drop a video file here or browse your workspace to start a new transcode job.",
  });

  const uploadFileToBucket = (file) => {
    setIsUploading(true);
    setSelectedFile(file);
    setUploadProgress(0);
    setMessage({ type: "info", text: `Transferring ${file.name} to secure storage...` });

    const formData = new FormData();
    formData.append("file", file);
    formData.append("title", file.name.replace(/\.[^.]+$/, ""));

    const xhr = new XMLHttpRequest();
    xhr.open("POST", "/api/v1/upload");

    xhr.upload.addEventListener("progress", (event) => {
      if (event.lengthComputable) {
        setUploadProgress(Math.round((event.loaded / event.total) * 100));
      }
    });

    xhr.onload = () => {
      setIsUploading(false);
      if (xhr.status >= 200 && xhr.status < 300) {
        let response = {};
        try {
          response = JSON.parse(xhr.responseText);
        } catch {
          // ignore malformed body, we still consider the transfer complete
        }
        setUploadProgress(100);
        setMessage({
          type: "success",
          text: `${file.name} is uploaded and queued. Track it in the pipeline list below.`,
        });
        if (onUploadComplete) onUploadComplete(response.videoId);
      } else {
        let errorText = "The file upload failed. Please try again.";
        try {
          errorText = JSON.parse(xhr.responseText).error || errorText;
        } catch {
          // keep default message
        }
        setUploadProgress(0);
        setMessage({ type: "error", text: errorText });
      }
      setSelectedFile(null);
      if (inputRef.current) inputRef.current.value = "";
    };

    xhr.onerror = () => {
      setIsUploading(false);
      setUploadProgress(0);
      setMessage({ type: "error", text: "The file upload failed. Please try again." });
      setSelectedFile(null);
      if (inputRef.current) inputRef.current.value = "";
    };

    xhr.send(formData);
  };

  const handleFileSelect = (file) => {
    if (!file) return;
    uploadFileToBucket(file);
  };

  return (
    <div
      data-tour="upload-dropzone"
      className="rounded-[28px] border border-white/10 bg-slate-900/70 p-6 shadow-xl shadow-slate-950/20"
    >
      <div className="flex items-center justify-between">
        <div>
          <p className="text-sm uppercase tracking-[0.3em] text-slate-400">Upload</p>
          <h2 className="mt-1 text-xl font-semibold text-white">Start a new transcode job</h2>
        </div>
        <div className="rounded-full border border-cyan-400/30 bg-cyan-500/10 px-3 py-1 text-sm font-medium text-cyan-200">
          Secure transfer
        </div>
      </div>

      <label
        htmlFor="video-picker"
        onDragOver={(event) => {
          event.preventDefault();
          setIsDragActive(true);
        }}
        onDragLeave={() => setIsDragActive(false)}
        onDrop={(event) => {
          event.preventDefault();
          setIsDragActive(false);
          if (!isUploading) handleFileSelect(event.dataTransfer.files?.[0]);
        }}
        className={`mt-6 flex cursor-pointer flex-col items-center justify-center rounded-3xl border border-dashed px-6 py-12 text-center transition ${
          isDragActive
            ? "border-cyan-300 bg-cyan-500/15"
            : "border-cyan-400/30 bg-gradient-to-br from-cyan-500/10 via-slate-950/80 to-slate-900 hover:border-cyan-300/60 hover:bg-cyan-500/15"
        } ${isUploading ? "pointer-events-none opacity-70" : ""}`}
      >
        <div className="rounded-full border border-cyan-400/30 bg-cyan-500/10 p-3 text-cyan-200">
          <UploadCloudIcon className="h-6 w-6" />
        </div>
        <p className="mt-4 text-lg font-semibold text-white">{isUploading ? "Uploading..." : "Choose or drop a video file"}</p>
        <p className="mt-2 text-sm text-slate-400">MP4, MOV, and other common formats, up to 100MB.</p>
        <span className="mt-5 rounded-full border border-white/10 bg-white/10 px-4 py-2 text-sm font-medium text-slate-200">
          Browse files
        </span>
      </label>

      <input
        ref={inputRef}
        type="file"
        id="video-picker"
        accept="video/mp4,video/x-m4v,video/*"
        onChange={(event) => handleFileSelect(event.target.files?.[0])}
        className="sr-only"
      />

      <div className="mt-5 rounded-2xl border border-white/10 bg-slate-950/70 p-4">
        <div className="flex items-center justify-between text-sm text-slate-300">
          <span>File transfer</span>
          <span>{isUploading || uploadProgress > 0 ? `${uploadProgress}%` : "Idle"}</span>
        </div>
        <div className="mt-2 h-2 overflow-hidden rounded-full bg-slate-800">
          <div
            className="h-full rounded-full bg-gradient-to-r from-cyan-400 via-sky-400 to-emerald-400 transition-all duration-200"
            style={{ width: `${uploadProgress}%` }}
          />
        </div>
        <div
          className={`mt-3 flex items-start gap-2 text-sm ${
            message.type === "error" ? "text-rose-200" : message.type === "success" ? "text-emerald-200" : "text-slate-300"
          }`}
        >
          {message.type === "success" && <CheckCircleIcon className="mt-0.5 h-4 w-4 shrink-0" />}
          {message.type === "error" && <AlertCircleIcon className="mt-0.5 h-4 w-4 shrink-0" />}
          <span>{message.text}</span>
        </div>
        {selectedFile && (
          <div className="mt-3 flex items-center justify-between rounded-xl border border-white/10 bg-white/5 px-3 py-2 text-sm text-slate-300">
            <span className="truncate">{selectedFile.name}</span>
            <span className="shrink-0">{(selectedFile.size / (1024 * 1024)).toFixed(1)} MB</span>
          </div>
        )}
      </div>

      <p className="mt-4 text-xs text-slate-500">
        Once the transfer finishes, the file is handed off to the transcoding pipeline. This byte-transfer bar is the only
        step with a true percentage — everything after it is tracked as real pipeline checkpoints below, not a guess.
      </p>
    </div>
  );
};

export default Upload;
