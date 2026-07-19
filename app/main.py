import os
from fastapi import FastAPI, BackgroundTasks, Request, Response
import asyncio
import httpx
from pydantic import BaseModel
from logger import emit_log, correlation_id_var
import uuid
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.sampling import TraceIdRatioBased
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
from opentelemetry.sdk.resources import Resource
import time
from metrics import (
    HTTP_REQUEST_DURATION_SECONDS,
    HTTP_REQUESTS_TOTAL,
    ORDERS_CREATED_TOTAL,
    PAYMENT_FAILURES_TOTAL,
)
from prometheus_client import REGISTRY, generate_latest, CONTENT_TYPE_LATEST

# --- Configuration from environment variables ---
SERVICE_NAME = os.environ.get("SERVICE_NAME", "ecommerce-api")
OTEL_ENDPOINT = os.environ.get(
    "OTEL_EXPORTER_OTLP_TRACES_ENDPOINT", "http://jaeger:4318/v1/traces"
)
OTEL_SAMPLING_RATE = float(os.environ.get("OTEL_SAMPLING_RATE", "0.15"))
PAYMENT_GATEWAY_URL = os.environ.get(
    "PAYMENT_GATEWAY_URL", "https://httpbin.org/delay/1"
)

# --- OPENTELEMETRY SETUP (must be before app creation for best practice) ---
resource = Resource.create({"service.name": SERVICE_NAME})
sampler = TraceIdRatioBased(OTEL_SAMPLING_RATE)
provider = TracerProvider(resource=resource, sampler=sampler)

otlp_exporter = OTLPSpanExporter(endpoint=OTEL_ENDPOINT)
processor = BatchSpanProcessor(otlp_exporter)
provider.add_span_processor(processor)
trace.set_tracer_provider(provider)

tracer = trace.get_tracer(__name__)

app = FastAPI(title="E-Commerce API")

# --- Auto-instrumentation ---
FastAPIInstrumentor.instrument_app(app)
HTTPXClientInstrumentor().instrument()


# --- METRICS ENDPOINT (classic Prometheus format) ---
@app.get("/metrics")
def get_metrics():
    return Response(
        generate_latest(REGISTRY), media_type=CONTENT_TYPE_LATEST
    )


# --- METRICS MIDDLEWARE ---
@app.middleware("http")
async def metrics_middleware(request: Request, call_next):
    start_time = time.time()
    route = request.url.path
    method = request.method

    response = await call_next(request)

    if route == "/metrics":
        return response

    process_time = time.time() - start_time
    status_code = str(response.status_code)

    HTTP_REQUESTS_TOTAL.labels(
        method=method, endpoint=route, http_status=status_code
    ).inc()

    # Extract Trace ID for Exemplar
    span = trace.get_current_span()
    trace_context = span.get_span_context()

    exemplar = None
    if trace_context.is_valid:
        trace_id = format(trace_context.trace_id, "032x")
        exemplar = {"TraceID": trace_id}

    HTTP_REQUEST_DURATION_SECONDS.labels(
        method=method, endpoint=route
    ).observe(process_time, exemplar=exemplar)

    return response


# --- CORRELATION ID MIDDLEWARE ---
@app.middleware("http")
async def context_middleware(request: Request, call_next):
    req_id = request.headers.get("x-correlation-id", str(uuid.uuid4()))
    token = correlation_id_var.set(req_id)
    emit_log("info", f"Incoming Request: {request.method} {request.url.path}")
    response = await call_next(request)
    emit_log("info", f"Completed Request with {response.status_code}")
    correlation_id_var.reset(token)
    return response


# --- DATA MODEL ---
class OrderRequest(BaseModel):
    product_id: int
    quantity: int


# --- REPOSITORY LAYER (simulated DB with 50ms delay) ---
async def save_order_in_db(order_data: dict) -> dict:
    with tracer.start_as_current_span("Repository.SaveOrder") as span:
        span.set_attribute("db.system", "in-memory")
        span.set_attribute("order.id", order_data.get("id", "unknown"))
        await asyncio.sleep(0.05)
        order_data["status"] = "Saved"
        emit_log("info", f"Order {order_data['id']} persisted to database")
        return order_data


# --- BACKGROUND WORKER ---
async def send_confirmation_email(order_id: str, parent_correlation_id: str):
    """Background job — re-injects correlation_id for log cohesion."""
    token = correlation_id_var.set(parent_correlation_id)
    with tracer.start_as_current_span("Worker.SendConfirmationEmail") as span:
        span.set_attribute("order.id", order_id)
        span.set_attribute("worker.type", "email")
        await asyncio.sleep(0.02)
        emit_log("info", f"Background: Confirmation email sent for order {order_id}")
    correlation_id_var.reset(token)


# --- SERVICE LAYER ---
async def process_payment(order: dict) -> bool:
    """Calls mock payment gateway — HTTPX auto-instrumentation injects traceparent."""
    with tracer.start_as_current_span("Service.ProcessPayment") as span:
        span.set_attribute("order.id", order.get("id", "unknown"))
        span.set_attribute("payment.gateway", PAYMENT_GATEWAY_URL)

        async with httpx.AsyncClient() as client:
            try:
                response = await client.get(PAYMENT_GATEWAY_URL, timeout=10.0)
                success = response.status_code == 200
                span.set_attribute("payment.success", success)
                emit_log("info", f"Payment gateway responded with {response.status_code}")
                return success
            except httpx.RequestError as exc:
                span.record_exception(exc)
                emit_log("error", f"Payment gateway error: {exc}")
                return False


# --- CONTROLLER LAYER ---
@app.post("/api/v1/orders/")
async def create_order(request: OrderRequest, background_tasks: BackgroundTasks):
    emit_log("info", "Starting Order Creation Process")

    order_data = request.model_dump()
    order_data["id"] = str(uuid.uuid4())[:8]

    # Service layer: process payment
    payment_success = await process_payment(order_data)
    if not payment_success:
        emit_log("error", "Payment failed — order rejected")
        PAYMENT_FAILURES_TOTAL.inc()
        return {"status": "failed", "reason": "Payment gateway failed"}

    # Repository layer: persist order
    saved_order = await save_order_in_db(order_data)

    # Dispatch background worker with correlation context
    current_id = correlation_id_var.get()
    background_tasks.add_task(send_confirmation_email, saved_order["id"], current_id)

    emit_log("info", f"Order {saved_order['id']} created successfully")
    ORDERS_CREATED_TOTAL.inc()
    return {"status": "success", "order": saved_order}


@app.get("/health")
async def health_check():
    return {"status": "healthy"}
