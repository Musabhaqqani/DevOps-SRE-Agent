import { useContext } from "react";
import { UploadsContext } from "./uploads-context-value";

export const useUploads = () => {
  const ctx = useContext(UploadsContext);
  if (!ctx) throw new Error("useUploads must be used within an UploadsProvider");
  return ctx;
};
