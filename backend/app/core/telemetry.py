"""OpenTelemetry bootstrap — issue #210.

Call configure_otel(app) once right after the FastAPI app is created.

OTEL_ENABLED=false (default) is a safe no-op that requires no OTel packages
installed — imports are deferred until tracing is actually enabled.
Set OTEL_ENABLED=true + OTEL_EXPORTER_OTLP_ENDPOINT on Railway to export
distributed traces and metrics via OTLP/HTTP.
"""
import logging

from fastapi import FastAPI

from app.core.config import settings

logger = logging.getLogger(__name__)


def configure_otel(app: FastAPI) -> None:
    if not settings.OTEL_ENABLED:
        logger.debug("OTel disabled — skipping instrumentation")
        return

    # Lazy imports: OTel packages only required when OTEL_ENABLED=true.
    from opentelemetry import metrics, trace
    from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
    from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
    from opentelemetry.instrumentation.redis import RedisInstrumentor
    from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor
    from opentelemetry.sdk.metrics import MeterProvider
    from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
    from opentelemetry.sdk.resources import SERVICE_NAME, Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    resource = Resource({SERVICE_NAME: settings.OTEL_SERVICE_NAME})
    endpoint = settings.OTEL_EXPORTER_OTLP_ENDPOINT

    tracer_provider = TracerProvider(resource=resource)
    tracer_provider.add_span_processor(
        BatchSpanProcessor(OTLPSpanExporter(endpoint=f"{endpoint}/v1/traces"))
    )
    trace.set_tracer_provider(tracer_provider)

    meter_provider = MeterProvider(
        resource=resource,
        metric_readers=[
            PeriodicExportingMetricReader(
                OTLPMetricExporter(endpoint=f"{endpoint}/v1/metrics")
            )
        ],
    )
    metrics.set_meter_provider(meter_provider)

    # Auto-instrument library integrations.
    # SQLAlchemy: pass sync_engine so the instrumentor attaches core events.
    from app.core.database import engine
    FastAPIInstrumentor.instrument_app(app)
    SQLAlchemyInstrumentor().instrument(engine=engine.sync_engine, enable_commenter=True)
    HTTPXClientInstrumentor().instrument()
    RedisInstrumentor().instrument()

    logger.info("OTel configured — exporting to %s", endpoint)
