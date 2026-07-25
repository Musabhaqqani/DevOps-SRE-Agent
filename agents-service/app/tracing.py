"""Bridges this service's manual + auto-instrumented spans to SigNoz via the
OTel Traces SDK — the Python counterpart to Video-Streaming-App/tracing.js.
Call `configure_tracing()` once at process startup (app/main.py's module top,
before `app = FastAPI(...)`; app/worker.py's module top, before `async def
main()`) — same OTEL_SERVICE_NAME/OTEL_EXPORTER_OTLP_ENDPOINT env vars and
no-op-if-unset behavior as `configure_logging()` (app/observability.py), so
one missing env var disables both signals together, not one silently and the
other loudly.

Every other module should import the module-level `tracer` below rather than
calling `trace.get_tracer(__name__)` itself — SigNoz's trace view groups by
span name and service.name, not by which Python module opened the span, so a
single shared tracer avoids repeating that boilerplate per file for no
filtering benefit.
"""

import logging
import os

from opentelemetry import trace

logger = logging.getLogger("agents_service.tracing")

# Safe to import at any module's top level even before configure_tracing()
# has run — trace.get_tracer() always returns a usable Tracer (a no-op one
# until a real TracerProvider is installed), same as
# logging.getLogger(__name__) is safe before configure_logging() runs.
tracer = trace.get_tracer("agents_service")


def configure_tracing() -> None:
    service_name = os.environ.get("OTEL_SERVICE_NAME", "agents-service")
    otlp_endpoint = os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT")
    if not otlp_endpoint:
        # e.g. standalone runs outside docker-compose, or the RCA sandbox
        # image (not on signoz-net) — fall back to no tracing, same as
        # configure_logging()'s and tracing.js's no-op path.
        logger.warning(
            "OTEL_EXPORTER_OTLP_ENDPOINT not set — traces will not be exported to SigNoz"
        )
        return

    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    provider = TracerProvider(resource=Resource.create({"service.name": service_name}))
    provider.add_span_processor(
        BatchSpanProcessor(OTLPSpanExporter(endpoint=f"{otlp_endpoint}/v1/traces"))
    )
    trace.set_tracer_provider(provider)

    _instrument_libraries()


def _instrument_libraries() -> None:
    """Global, app-instance-free instrumentors — httpx/redis/SQLAlchemy all
    patch at the library/transport level (unlike FastAPI, see
    instrument_fastapi_app() below), so there's nothing else to pass them."""
    from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
    from opentelemetry.instrumentation.redis import RedisInstrumentor
    from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor

    HTTPXClientInstrumentor().instrument()
    RedisInstrumentor().instrument()
    # No `engine=` kwarg: instruments every SQLAlchemy Engine created from
    # here on, including app/integrations/db.py's get_engine(), which is
    # always called after this (configure_tracing() runs at module top in
    # both main.py and worker.py, before either builds an engine).
    SQLAlchemyInstrumentor().instrument()


def instrument_fastapi_app(app) -> None:
    """Separate from configure_tracing() because FastAPIInstrumentor needs
    the live `app` instance, which doesn't exist yet at configure_tracing()'s
    call site (main.py's module top, before `app = FastAPI(...)`). Call this
    right after constructing `app`. Re-checks OTEL_EXPORTER_OTLP_ENDPOINT
    itself so main.py doesn't need its own guard — mirrors
    configure_tracing()'s self-contained no-op behavior."""
    if not os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT"):
        return
    from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor

    FastAPIInstrumentor.instrument_app(app)
