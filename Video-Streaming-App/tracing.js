// Loaded via `NODE_OPTIONS=--require /app/tracing.js` (set in docker-compose.yml
// for node-backend only) so auto-instrumentation patches http/express/ioredis
// before index.js requires them. Not imported directly from app code.
import { NodeSDK } from "@opentelemetry/sdk-node";
import { OTLPTraceExporter } from "@opentelemetry/exporter-trace-otlp-http";
import { getNodeAutoInstrumentations } from "@opentelemetry/auto-instrumentations-node";
import { Resource } from "@opentelemetry/resources";
import { ATTR_SERVICE_NAME } from "@opentelemetry/semantic-conventions";

const otlpEndpoint = process.env.OTEL_EXPORTER_OTLP_ENDPOINT;

if (otlpEndpoint) {
  const serviceName = process.env.OTEL_SERVICE_NAME || "video-streaming-app-backend";

  const sdk = new NodeSDK({
    resource: new Resource({ [ATTR_SERVICE_NAME]: serviceName }),
    traceExporter: new OTLPTraceExporter({ url: `${otlpEndpoint}/v1/traces` }),
    instrumentations: [getNodeAutoInstrumentations()],
  });

  sdk.start();

  process.on("SIGTERM", () => {
    sdk.shutdown().finally(() => process.exit(0));
  });
} else {
  // No collector configured (e.g. `npm run dev` outside Docker, or the RCA
  // sandbox image, which isn't on signoz-net) — skip tracing entirely.
  console.warn("[tracing] OTEL_EXPORTER_OTLP_ENDPOINT not set, OpenTelemetry tracing disabled.");
}
