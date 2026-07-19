from fastapi import FastAPI,BackgroundTasks,Request
import asyncio
import httpx
from pydantic import BaseModel
from logger import emit_log,correlation_id_var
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
from metrics import HTTP_REQUEST_DURATION_SECONDS,HTTP_REQUESTS_TOTAL
from metrics import ORDERS_CREATED_TOTAL,PAYMENTS_FAILURES_TOTAL

app = FastAPI(title="E-Commerce API")

from fastapi import Response
from prometheus_client import REGISTRY
from prometheus_client.openmetrics.exposition import generate_latest, CONTENT_TYPE_LATEST

# --- METRICS SETUP ---
@app.get("/metrics")
def get_metrics():
    # generate_latest with CONTENT_TYPE_LATEST forces OpenMetrics format
    return Response(generate_latest(REGISTRY), media_type=CONTENT_TYPE_LATEST)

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
        method=method,
        endpoint=route,
        http_status=status_code
    ).inc()
    
    # --- NEW: Extract Trace ID for Exemplar ---
    span = trace.get_current_span()
    trace_context = span.get_span_context()
    
    exemplar = None
    if trace_context.is_valid:
        # Format as 32-character hex for Jaeger compatibility
        trace_id = format(trace_context.trace_id, "032x")
        exemplar = {"TraceID": trace_id}
        
    # --- NEW: Pass the exemplar to the observer ---
    HTTP_REQUEST_DURATION_SECONDS.labels(
        method=method,
        endpoint=route,
    ).observe(process_time, exemplar=exemplar)   
    
    return response
# --- OPENTELEMETRY SETUP ---
resource = Resource.create({"service.name": "ecommerce-api"})

sampler = TraceIdRatioBased(0.15)
provider = TracerProvider(resource=resource, sampler=sampler)

otlp_exporter = OTLPSpanExporter(endpoint="http://jaeger:4318/v1/traces")
processor = BatchSpanProcessor(otlp_exporter)

provider.add_span_processor(processor)
trace.set_tracer_provider(provider)

FastAPIInstrumentor.instrument_app(app)
HTTPXClientInstrumentor().instrument()

tracer = trace.get_tracer(__name__)

@app.middleware("http")
async def context_middleware (request:Request,call_next):
    req_id=request.headers.get("x-correlation-id",str(uuid.uuid4()))
    token=correlation_id_var.set(req_id)
    emit_log(f"Info",f"Incoming Request:{request.method} {request.url.path}")
    response=await call_next(request)
    emit_log(f"info",f"Completed Request with {response.status_code}")
    correlation_id_var.reset(token)
    return response
class OrderRequest(BaseModel):
    product_id:int
    quantity:int

async def save_order_in_db(order_data:dict)->dict:
    await  asyncio.sleep(0.05)
    order_data["status"]="Saved"
    return order_data

async def send_confirmation_email(order_id: str, parent_correlation_id: str):
    # Manually re-inject the context into this new isolated background thread
    token = correlation_id_var.set(parent_correlation_id)
    await asyncio.sleep(0.02)
    emit_log("info", f"Background: Email sent for {order_id}")
    correlation_id_var.reset(token)

 
async def process_payment(order: dict) -> bool:
    # 1. Start a manual child span
    with tracer.start_as_current_span("Service.ProcessPayment") as span:
        # 2. Add custom metadata to the span
        span.set_attribute("order.id", order.get("id", "unknown"))
        span.set_attribute("payment.gateway", "mock-httpbin")
        
        async with httpx.AsyncClient() as client:
            try:
                response = await client.get("https://www.cloudflare.com/")
                return response.status_code == 200
            except httpx.RequestError as exc:
                # 3. Record the exact exception in the trace if it fails
                span.record_exception(exc)
                return False
            
@app.post("/api/v1/orders/")
async def create_order(request:OrderRequest,background_tasks:BackgroundTasks):
     emit_log("info","Starting Order Creation Process")
     order_data=request.model_dump()
     order_data["id"]="ord_123"
     payment_success=await process_payment(order_data)
     if not payment_success:
         emit_log("error","payment failed")
         PAYMENTS_FAILURES_TOTAL.inc()
         return {"status":"failed","reason":"Payment gateway failed"}
     saved_order=await save_order_in_db(order_data)
     current_id=correlation_id_var.get()
     background_tasks.add_task(send_confirmation_email,saved_order["id"],current_id)
     emit_log("info","order created Successfully")
     ORDERS_CREATED_TOTAL.inc()
     return {"status":"success","order":saved_order}






    
