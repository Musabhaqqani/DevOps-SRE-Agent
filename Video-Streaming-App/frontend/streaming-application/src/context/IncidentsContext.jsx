import React, { useCallback, useEffect, useRef, useState } from "react";
import { IncidentsContext } from "./incidents-context-value";
import { isActiveIncident } from "../lib/incidentPipeline";

const ACTIVE_POLL_MS = 3000;
const IDLE_POLL_MS = 15000;

export const IncidentsProvider = ({ children }) => {
  const [incidents, setIncidents] = useState([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState("");
  const timerRef = useRef(null);

  const fetchIncidents = useCallback(async () => {
    try {
      const res = await fetch("/incidents");
      if (!res.ok) throw new Error("Unable to load incidents");
      const data = await res.json();
      setIncidents(Array.isArray(data) ? data : []);
      setError("");
    } catch (err) {
      console.error("Unable to load incidents feed", err);
      setError("Unable to load live incident status right now.");
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchIncidents();
  }, [fetchIncidents]);

  useEffect(() => {
    const hasActiveIncident = incidents.some(isActiveIncident);
    const delay = hasActiveIncident ? ACTIVE_POLL_MS : IDLE_POLL_MS;

    timerRef.current = window.setTimeout(fetchIncidents, delay);
    return () => window.clearTimeout(timerRef.current);
  }, [incidents, fetchIncidents]);

  const value = {
    incidents,
    isLoading,
    error,
    refresh: fetchIncidents,
    activeCount: incidents.filter(isActiveIncident).length,
  };

  return <IncidentsContext.Provider value={value}>{children}</IncidentsContext.Provider>;
};
