import json
import contextvars
from datetime import datetime,timezone

correlation_id_var=contextvars.ContextVar("correlation_id",default="unknown")
def emit_log(level:str,message:str):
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
