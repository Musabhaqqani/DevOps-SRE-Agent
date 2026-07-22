"""A tiny stand-in for SigNoz's log-query API, for local/manual testing only.

`app/integrations/signoz_client.py` calls a real SigNoz instance's
`GET /api/v1/logs`; there's no SigNoz in this local stack, so the Log Agent
would otherwise get nothing to work with when a worker actually runs an
incident cycle. Point `SIGNOZ_API_URL` at this instead (docker-compose.yml's
`fake-signoz` service does this for `agents-worker`) to hand the RCA
pipeline one concrete, realistic error log to investigate.

Not part of the `app` package on purpose — this never ships, it's a local
testing aid only.
"""

from datetime import UTC, datetime

from fastapi import FastAPI, Query

app = FastAPI(title="fake-signoz")

DUMMY_ERROR_LOGS = [
    {
        "timestamp": datetime.now(UTC).isoformat(),
        "severity": "error",
        "service": "video-streaming-app-backend",
        "message": (
            "TypeError: Cannot read properties of undefined (reading 'id') "
            "at uploadHandler (routes/upload.js:42:19)"
        ),
        "trace": (
            "TypeError: Cannot read properties of undefined (reading 'id')\n"
            "    at uploadHandler (/app/routes/upload.js:42:19)\n"
            "    at Layer.handle [as handle_request] "
            "(/app/node_modules/express/lib/router/layer.js:95:5)\n"
            "    at next (/app/node_modules/express/lib/router/route.js:149:13)"
        ),
    },
    {
        "timestamp": datetime.now(UTC).isoformat(),
        "severity": "error",
        "service": "video-streaming-app-backend",
        "message": "POST /api/v1/upload 500 — 3 requests failed in the last 60s",
    },
]


@app.get("/api/v1/logs")
def get_logs(
    service: str = Query(default=""),
    start: str = Query(default=""),
    end: str = Query(default=""),
):
    if service and service != "video-streaming-app-backend":
        return {"logs": []}
    return {"logs": DUMMY_ERROR_LOGS}
