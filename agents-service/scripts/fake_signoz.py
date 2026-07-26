"""A tiny stand-in for SigNoz's log-query API, for local/manual testing only.

`app/integrations/signoz_client.py` calls a real SigNoz instance's
`GET /api/v1/logs`; there's no SigNoz in this local stack, so the Log Agent
would otherwise get nothing to work with when a worker actually runs an
incident cycle. Point `SIGNOZ_API_URL` at this instead (docker-compose.yml's
`fake-signoz` service does this for `agents-worker`) to hand the RCA
pipeline one concrete, realistic error log to investigate.

Mutable by design: `Video-Streaming-App/lib/reportIncident.js` POSTs here
the instant a real request crashes (including one the stress-test platform
induces), so the Log Agent's evidence always reflects whatever's *actually*
broken right now, not a frozen snapshot. `GET` falls back to a seeded
default (below) so there's still something to work with before any real
failure has happened yet.

Not part of the `app` package on purpose — this never ships, it's a local
testing aid only.
"""

from datetime import UTC, datetime
from typing import Any

from fastapi import FastAPI, Query

app = FastAPI(title="fake-signoz")

# Seeded default: describes the real, currently-planted bug in
# routes/authorizeRoute.js's live `/api/v1/upload` handler (a typo'd
# `req.file.orginalname` — missing "i" — makes `path.basename(undefined)`
# throw). This is what a fresh stack shows before any real upload has
# actually failed; a real crash overwrites it via POST (below).
_DEFAULT_LOG: dict[str, Any] = {
    "timestamp": datetime.now(UTC).isoformat(),
    "severity": "error",
    "service": "video-streaming-app-backend",
    "message": (
        'TypeError [ERR_INVALID_ARG_TYPE]: The "path" argument must be of type '
        "string. Received undefined at authorizeRoute.post (routes/authorizeRoute.js:62)"
    ),
    "trace": (
        'TypeError [ERR_INVALID_ARG_TYPE]: The "path" argument must be of type '
        "string. Received undefined\n"
        "    at Object.basename (node:path:1210:5)\n"
        "    at file:///app/routes/authorizeRoute.js:62:20"
    ),
}

_log_store: dict[str, list[dict[str, Any]]] = {"video-streaming-app-backend": [_DEFAULT_LOG]}
_MAX_LOGS_PER_SERVICE = 5


@app.get("/api/v1/logs")
def get_logs(
    service: str = Query(default=""),
    start: str = Query(default=""),
    end: str = Query(default=""),
):
    return {"logs": _log_store.get(service, [])}


@app.post("/api/v1/logs")
def report_log(entry: dict[str, Any]):
    """Real-time log ingestion — a real service (or reportIncident.js)
    reporting what actually just happened. Newest first, capped per
    service so this can't grow unbounded across a long demo session."""
    service = entry.get("service", "")
    if not service:
        return {"stored": False, "reason": "missing 'service'"}
    entries = _log_store.setdefault(service, [])
    entries.insert(0, entry)
    del entries[_MAX_LOGS_PER_SERVICE:]
    return {"stored": True}
