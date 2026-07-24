"""Bridges Python's stdlib `logging` (used everywhere in this codebase) to
SigNoz via the OTel Logs SDK — the Python counterpart to
Video-Streaming-App/logger.js. Call `configure_logging()` once at process
startup (app/main.py's lifespan, app/worker.py's main()) before any other
module's `logging.getLogger(...)` calls emit; every existing `logger.info`/
`logger.warning`/`logger.exception` call in the codebase then ships to
SigNoz automatically, with no per-call-site changes needed.
"""

import logging
import os

_ROOT_LOG_FORMAT = "%(asctime)s %(name)s %(levelname)s %(message)s"


def configure_logging() -> None:
    logging.basicConfig(level=logging.INFO, format=_ROOT_LOG_FORMAT)

    service_name = os.environ.get("OTEL_SERVICE_NAME", "agents-service")
    otlp_endpoint = os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT")
    if not otlp_endpoint:
        # e.g. standalone runs outside docker-compose, or the RCA sandbox
        # image (not on signoz-net) — fall back to stdout-only, same as
        # tracing.js's no-op path when OTEL_EXPORTER_OTLP_ENDPOINT is unset.
        logging.getLogger(service_name).warning(
            "OTEL_EXPORTER_OTLP_ENDPOINT not set — logs will stay local to this container "
            "(not visible in SigNoz)"
        )
        return

    from opentelemetry._logs import set_logger_provider
    from opentelemetry.exporter.otlp.proto.http._log_exporter import OTLPLogExporter
    from opentelemetry.sdk._logs import LoggerProvider, LoggingHandler
    from opentelemetry.sdk._logs.export import BatchLogRecordProcessor
    from opentelemetry.sdk.resources import Resource

    provider = LoggerProvider(resource=Resource.create({"service.name": service_name}))
    provider.add_log_record_processor(
        BatchLogRecordProcessor(OTLPLogExporter(endpoint=f"{otlp_endpoint}/v1/logs"))
    )
    set_logger_provider(provider)

    # Attached to the root logger so every module's `logging.getLogger(__name__
    # / "agents_service.*")` call — already used throughout this codebase —
    # is captured without touching those call sites.
    logging.getLogger().addHandler(LoggingHandler(level=logging.INFO, logger_provider=provider))
