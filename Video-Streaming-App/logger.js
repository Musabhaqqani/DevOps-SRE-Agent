// Thin wrapper around the OTel Logs SDK: emits structured log records to the
// collector (when OTEL_EXPORTER_OTLP_ENDPOINT is set) in addition to
// console output, so SigNoz has real log evidence for the RCA Log Agent
// instead of the old fake_signoz.py stub.
import { logs, SeverityNumber } from "@opentelemetry/api-logs";
import { LoggerProvider, BatchLogRecordProcessor } from "@opentelemetry/sdk-logs";
import { OTLPLogExporter } from "@opentelemetry/exporter-logs-otlp-http";
import { Resource } from "@opentelemetry/resources";
import { ATTR_SERVICE_NAME } from "@opentelemetry/semantic-conventions";

const otlpEndpoint = process.env.OTEL_EXPORTER_OTLP_ENDPOINT;
const serviceName = process.env.OTEL_SERVICE_NAME || "video-streaming-app-backend";

let otelLogger = null;

if (otlpEndpoint) {
  const loggerProvider = new LoggerProvider({
    resource: new Resource({ [ATTR_SERVICE_NAME]: serviceName }),
  });
  loggerProvider.addLogRecordProcessor(
    new BatchLogRecordProcessor(new OTLPLogExporter({ url: `${otlpEndpoint}/v1/logs` })),
  );
  logs.setGlobalLoggerProvider(loggerProvider);
  otelLogger = logs.getLogger(serviceName);
}

const emit = (severityNumber, severityText, message, attributes) => {
  if (!otelLogger) return;
  otelLogger.emit({ severityNumber, severityText, body: message, attributes: attributes || {} });
};

export const logger = {
  info(message, attributes) {
    console.log(message);
    emit(SeverityNumber.INFO, "INFO", message, attributes);
  },
  warn(message, attributes) {
    console.warn(message);
    emit(SeverityNumber.WARN, "WARN", message, attributes);
  },
  error(message, attributes) {
    console.error(message);
    emit(SeverityNumber.ERROR, "ERROR", message, attributes);
  },
};
