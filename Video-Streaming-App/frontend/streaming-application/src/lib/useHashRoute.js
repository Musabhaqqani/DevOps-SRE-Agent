import { useEffect, useState } from "react";

const VALID_ROUTES = ["library", "uploads", "incidents", "pull-requests", "pipeline"];

// Route can carry one optional param after it (e.g. #/incidents/<id>) — used
// to deep-link to a specific incident/PR from elsewhere in the app (the
// incident detail's PR link, or reject() sending the reviewer back to watch
// the retry) instead of just landing on the page's default selection.
const parseHash = () => {
  const raw = window.location.hash.replace(/^#\/?/, "");
  const [routePart, ...rest] = raw.split("/");
  const route = VALID_ROUTES.includes(routePart) ? routePart : "library";
  const param = rest.length > 0 ? decodeURIComponent(rest.join("/")) : null;
  return { route, param };
};

export const useHashRoute = () => {
  const [state, setState] = useState(parseHash);

  useEffect(() => {
    const onHashChange = () => setState(parseHash());
    window.addEventListener("hashchange", onHashChange);
    return () => window.removeEventListener("hashchange", onHashChange);
  }, []);

  const navigate = (next, param) => {
    window.location.hash = param ? `/${next}/${encodeURIComponent(param)}` : `/${next}`;
  };

  return [state.route, navigate, state.param];
};
