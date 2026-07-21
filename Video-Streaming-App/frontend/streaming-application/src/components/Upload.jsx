import React, { useRef, useState } from "react";

const workflowSteps = [
  { id: 1, title: "Select media", description: "Choose a video file from your device" },
  { id: 2, title: "Secure upload", description: "The file is sent to Backblaze through the backend" },
  { id: 3, title: "Queue processing", description: "The video is marked for transcoding and orchestration" },
  { id: 4, title: "Publish ready stream", description: "Adaptive playback becomes available in the library" },
];

const Upload = ({ onUploadComplete }) => {
  const inputRef = useRef(null);
  const [selectedFile, setSelectedFile] = useState(null);
  const [isUploading, setIsUploading] = useState(false);
  const [activeStep, setActiveStep] = useState(0);
  const [message, setMessage] = useState({
    type: "info",
    text: "Drop a video file here or browse your workspace to start a new transcode workflow.",
  });

  const handleVideoUpload = async (event) => {
    const file = event.target.files?.[0];
    if (!file) return;
    setSelectedFile(file);
    await uploadFileToBucket(file);
  };

  const updateVideoStatus = async (videoId) => {
    const videoStatus = "processing";
    await fetch(`/api/v1/updateVideoStatus?videoId=${videoId}&status=${videoStatus}`, {
      method: "POST",
    });
  };

  const uploadFileToBucket = async (file) => {
    setIsUploading(true);
    setActiveStep(1);
    setMessage({ type: "info", text: `Preparing ${file.name} for secure upload...` });

    try {
      const formData = new FormData();
      formData.append("file", file);
      formData.append("title", file.name.replace(/\.[^.]+$/, ""));

      setActiveStep(2);
      setMessage({ type: "info", text: `Uploading ${file.name} to Backblaze storage...` });

      const response = await fetch("/api/v1/upload", {
        method: "POST",
        body: formData,
      });

      if (!response.ok) {
        const errorPayload = await response.json().catch(() => ({}));
        throw new Error(errorPayload.error || "The file upload failed. Please try again.");
      }

      setActiveStep(3);
      setMessage({ type: "success", text: `${file.name} was uploaded successfully and is now queued for processing.` });
      if (onUploadComplete) {
        onUploadComplete();
      }
    } catch (error) {
      setActiveStep(0);
      setMessage({ type: "error", text: error.message || "Upload did not complete." });
    } finally {
      setIsUploading(false);
      setSelectedFile(null);
      if (inputRef.current) {
        inputRef.current.value = "";
      }
    }
  };

  return (
    <div className="rounded-[28px] border border-white/10 bg-slate-900/70 p-6 shadow-xl shadow-slate-950/20">
      <div className="flex items-center justify-between">
        <div>
          <p className="text-sm uppercase tracking-[0.3em] text-slate-400">Upload</p>
          <h2 className="mt-1 text-2xl font-semibold text-white">New media request</h2>
        </div>
        <div className="rounded-full border border-cyan-400/30 bg-cyan-500/10 px-3 py-1 text-sm font-medium text-cyan-200">
          Secure transfer
        </div>
      </div>

      <label
        htmlFor="video-picker"
        className="mt-6 flex cursor-pointer flex-col items-center justify-center rounded-3xl border border-dashed border-cyan-400/30 bg-gradient-to-br from-cyan-500/10 via-slate-950/80 to-slate-900 px-6 py-12 text-center transition hover:border-cyan-300/60 hover:bg-cyan-500/15"
      >
        <div className="rounded-full border border-cyan-400/30 bg-cyan-500/10 p-3 text-cyan-200">
          <svg viewBox="0 0 24 24" className="h-6 w-6 fill-current" aria-hidden="true">
            <path d="M12 3a1 1 0 0 1 1 1v7.586l2.293-2.293a1 1 0 1 1 1.414 1.414l-4 4a1 1 0 0 1-1.414 0l-4-4a1 1 0 1 1 1.414-1.414L11 11.586V4a1 1 0 0 1 1-1Zm-7 13a1 1 0 0 1 1 1v1h12v-1a1 1 0 1 1 2 0v1a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2v-1a1 1 0 0 1 1-1Z" />
          </svg>
        </div>
        <p className="mt-4 text-lg font-semibold text-white">Choose a video file</p>
        <p className="mt-2 text-sm text-slate-400">MP4, MOV, and other common formats are supported.</p>
        <span className="mt-5 rounded-full border border-white/10 bg-white/10 px-4 py-2 text-sm font-medium text-slate-200">
          {isUploading ? "Uploading..." : "Browse files"}
        </span>
      </label>

      <input
        ref={inputRef}
        type="file"
        id="video-picker"
        accept="video/mp4,video/x-m4v,video/*"
        onChange={handleVideoUpload}
        className="sr-only"
      />

      <div className="mt-5 rounded-2xl border border-white/10 bg-slate-950/70 p-4">
        <div className={`text-sm ${message.type === "error" ? "text-rose-200" : message.type === "success" ? "text-emerald-200" : "text-slate-300"}`}>
          {message.text}
        </div>
        {selectedFile && (
          <div className="mt-3 flex items-center justify-between rounded-xl border border-white/10 bg-white/5 px-3 py-2 text-sm text-slate-300">
            <span>{selectedFile.name}</span>
            <span>{(selectedFile.size / (1024 * 1024)).toFixed(1)} MB</span>
          </div>
        )}
      </div>

      <div className="mt-5 grid gap-3 md:grid-cols-2">
        {workflowSteps.map((step, index) => {
          const isComplete = index < activeStep;
          const isActive = index === activeStep;
          return (
            <div
              key={step.id}
              className={`rounded-2xl border p-4 transition-all duration-300 ease-out ${isComplete ? "border-emerald-400/30 bg-emerald-500/10 shadow-lg shadow-emerald-500/10" : isActive ? "border-cyan-400/30 bg-cyan-500/10 shadow-lg shadow-cyan-500/10 animate-pulse" : "border-white/10 bg-slate-950/70"}`}
            >
              <div className="flex items-start gap-3">
                <div className={`mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-full text-sm font-semibold transition-all duration-300 ${isComplete ? "bg-emerald-500/20 text-emerald-200" : isActive ? "bg-cyan-500/20 text-cyan-200" : "bg-slate-800 text-slate-300"}`}>
                  {step.id}
                </div>
                <div>
                  <p className="text-sm font-semibold text-white">{step.title}</p>
                  <p className="mt-1 text-sm text-slate-400">{step.description}</p>
                </div>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
};

export default Upload;
