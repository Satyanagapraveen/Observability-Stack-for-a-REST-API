import json
import contextvars
from datetime import datetime,timezone
from opentelemetry import trace

correlation_id_var=contextvars.ContextVar("correlation_id",default="unknown")
def emit_log(level:str,message:str):
    # 1. Get the current active span from OpenTelemetry
    current_span = trace.get_current_span()
    span_context = current_span.get_span_context()
    
    # 2. Extract IDs if a valid trace is happening, otherwise default to empty
    trace_id = format(span_context.trace_id, "032x") if span_context.is_valid else ""
    span_id = format(span_context.span_id, "016x") if span_context.is_valid else ""
    log_data={
        "timestamp":datetime.now(timezone.utc).isoformat(),
        "log_level":level,
        "message":message,
        "service_name":"e-commerce-api",
        "correlation_id":correlation_id_var.get(),
        "trace_id":"phase4-pending",
        "span_id":"phase4-pending",
    }
    print(json.dumps(log_data))
