import os
import json
import contextvars
from datetime import datetime, timezone
from opentelemetry import trace

SERVICE_NAME = os.environ.get("SERVICE_NAME", "ecommerce-api")

correlation_id_var = contextvars.ContextVar("correlation_id", default="unknown")


def emit_log(level: str, message: str):
    """Emit a structured JSON log line to stdout with OTel context."""
    current_span = trace.get_current_span()
    span_context = current_span.get_span_context()

    trace_id = format(span_context.trace_id, "032x") if span_context.is_valid else ""
    span_id = format(span_context.span_id, "016x") if span_context.is_valid else ""

    log_data = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "log_level": level,
        "message": message,
        "service_name": SERVICE_NAME,
        "correlation_id": correlation_id_var.get(),
        "trace_id": trace_id,
        "span_id": span_id,
    }
    print(json.dumps(log_data))
