import { useContext } from "react";
import { IncidentsContext } from "./incidents-context-value";

export const useIncidents = () => {
  const ctx = useContext(IncidentsContext);
  if (!ctx) throw new Error("useIncidents must be used within an IncidentsProvider");
  return ctx;
};
