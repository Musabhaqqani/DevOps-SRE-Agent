import React, { useCallback, useEffect, useRef, useState } from "react";
import { UploadsContext } from "./uploads-context-value";
import { isActiveUpload } from "../lib/pipeline";

const ACTIVE_POLL_MS = 3000;
const IDLE_POLL_MS = 15000;

export const UploadsProvider = ({ children }) => {
  const [uploads, setUploads] = useState([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState("");
  const timerRef = useRef(null);

  const fetchUploads = useCallback(async () => {
    try {
      const res = await fetch("/api/v1/getAllUploads");
      if (!res.ok) throw new Error("Unable to load uploads");
      const data = await res.json();
      setUploads(Array.isArray(data) ? data : []);
      setError("");
    } catch (err) {
      console.error("Unable to load uploads feed", err);
      setError("Unable to load live upload status right now.");
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchUploads();
  }, [fetchUploads]);

  useEffect(() => {
    const hasActiveJob = uploads.some(isActiveUpload);
    const delay = hasActiveJob ? ACTIVE_POLL_MS : IDLE_POLL_MS;

    timerRef.current = window.setTimeout(fetchUploads, delay);
    return () => window.clearTimeout(timerRef.current);
  }, [uploads, fetchUploads]);

  const value = {
    uploads,
    isLoading,
    error,
    refresh: fetchUploads,
    activeCount: uploads.filter(isActiveUpload).length,
  };

  return <UploadsContext.Provider value={value}>{children}</UploadsContext.Provider>;
};
