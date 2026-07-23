import { useEffect, useState } from "react";

const VALID_ROUTES = ["library", "uploads", "incidents", "pull-requests", "pipeline"];

const parseRoute = () => {
  const hash = window.location.hash.replace(/^#\/?/, "");
  return VALID_ROUTES.includes(hash) ? hash : "library";
};

export const useHashRoute = () => {
  const [route, setRouteState] = useState(parseRoute);

  useEffect(() => {
    const onHashChange = () => setRouteState(parseRoute());
    window.addEventListener("hashchange", onHashChange);
    return () => window.removeEventListener("hashchange", onHashChange);
  }, []);

  const navigate = (next) => {
    window.location.hash = `/${next}`;
  };

  return [route, navigate];
};
