import pytest
from app.tracing import configure_tracing
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.util._once import Once


@pytest.fixture(autouse=True)
def _reset_global_tracer_provider(monkeypatch):
    """`trace.set_tracer_provider()` only ever succeeds once per process
    (guarded by a `Once`) — resetting both it and the installed provider
    around each test is what lets `configure_tracing()`'s "installs a real
    provider" behavior be asserted independent of what other tests in the
    suite already did to the global OTel state."""
    previous_provider = trace._TRACER_PROVIDER  # noqa: SLF001
    previous_once = trace._TRACER_PROVIDER_SET_ONCE  # noqa: SLF001
    monkeypatch.setattr(trace, "_TRACER_PROVIDER_SET_ONCE", Once())
    yield
    # Shut down whichever real provider this test installed so its
    # BatchSpanProcessor worker thread stops immediately, rather than
    # retrying against an unreachable otel-collector until atexit.
    installed = trace._TRACER_PROVIDER  # noqa: SLF001
    if isinstance(installed, TracerProvider):
        installed.shutdown()
    monkeypatch.setattr(trace, "_TRACER_PROVIDER", previous_provider)
    monkeypatch.setattr(trace, "_TRACER_PROVIDER_SET_ONCE", previous_once)


def test_configure_tracing_is_a_no_op_without_an_otlp_endpoint(monkeypatch, caplog):
    monkeypatch.delenv("OTEL_EXPORTER_OTLP_ENDPOINT", raising=False)

    configure_tracing()

    assert not isinstance(trace.get_tracer_provider(), TracerProvider)
    assert "OTEL_EXPORTER_OTLP_ENDPOINT not set" in caplog.text


def test_configure_tracing_installs_a_provider_with_the_service_name_resource(monkeypatch):
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://otel-collector:4318")
    monkeypatch.setenv("OTEL_SERVICE_NAME", "agents-api-test")

    configure_tracing()

    provider = trace.get_tracer_provider()
    assert isinstance(provider, TracerProvider)
    assert provider.resource.attributes["service.name"] == "agents-api-test"
