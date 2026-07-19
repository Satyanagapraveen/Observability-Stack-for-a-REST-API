# 🛒 E-Commerce API — Production-Grade Observability Stack

A fully instrumented REST API integrated with a comprehensive observability stack using **OpenTelemetry**, **Prometheus**, **Jaeger**, and **Grafana**. This project demonstrates production-ready practices for structured logging, distributed tracing, and metrics collection — the three pillars of observability.

---

## 📋 Table of Contents

- [Architecture Overview](#-architecture-overview)
- [Tech Stack](#-tech-stack)
- [Quick Start](#-quick-start)
- [API Reference](#-api-reference)
- [Observability Features](#-observability-features)
  - [Structured Logging](#1-structured-logging)
  - [Distributed Tracing](#2-distributed-tracing)
  - [Metrics](#3-metrics)
- [Correlation ID Propagation Strategy](#-correlation-id-propagation-strategy)
- [Grafana Dashboards](#-grafana-dashboards)
- [Testing & Validation](#-testing--validation)
- [Tracing a Request — End-to-End Demo](#-tracing-a-request--end-to-end-demo)
- [Project Structure](#-project-structure)
- [Configuration](#-configuration)
- [Troubleshooting](#-troubleshooting)

---

## 🏗 Architecture Overview

The system simulates an E-Commerce order processing pipeline with multiple internal layers, an external payment gateway call, and an asynchronous background worker — all fully instrumented for observability.

```
                    ┌─────────────────────────────────────────┐
                    │          Docker Compose Network         │
                    │                                         │
  HTTP Request ───▶ │  API (:8080) ──▶ Prometheus (:9090)    │
                    │    │                    │               │
                    │    │ OTLP               │ Data Source   │
                    │    ▼                    ▼               │
                    │  Jaeger (:16686) ──▶ Grafana (:3000)    │
                    └─────────────────────────────────────────┘
                            │
                            ▼
                    httpbin.org/delay/1
                    (Mock Payment Gateway)
```

For a detailed architecture diagram with data flows, see **[ARCHITECTURE.md](ARCHITECTURE.md)**.

---

## 🧰 Tech Stack

| Component | Technology | Purpose |
|-----------|-----------|---------|
| **API Framework** | FastAPI (Python 3.11) | REST API with async support |
| **Tracing** | OpenTelemetry SDK + OTLP Exporter | Distributed trace generation |
| **Trace Backend** | Jaeger (all-in-one) | Trace storage & visualization |
| **Metrics** | prometheus-client (Python) | Counter & histogram metrics |
| **Metrics Backend** | Prometheus | Time-series metrics scraping |
| **Dashboards** | Grafana | Unified visualization |
| **Orchestration** | Docker Compose | Multi-container orchestration |

---

## 🚀 Quick Start

### Prerequisites

- [Docker](https://docs.docker.com/get-docker/) (v20+)
- [Docker Compose](https://docs.docker.com/compose/) (v2+)
- `curl` (for testing)
- `bash` (for scripts)

### 1. Clone & Configure

```bash
git clone <repository-url>
cd ecommerce-Observability

# Create your environment file from the template
cp .env.example .env
```

### 2. Start the Stack

```bash
docker-compose up -d --build
```

This starts **4 containers** on a shared Docker network:

| Service | URL |
|---------|-----|
| **API** | http://localhost:8080 |
| **Prometheus** | http://localhost:9090 |
| **Grafana** | http://localhost:3000 (admin / admin) |
| **Jaeger UI** | http://localhost:16686 |

### 3. Verify Everything Works

```bash
bash tests/verify_stack.sh
```

### 4. Generate Traffic (populate dashboards)

```bash
# Send 100 requests with 5 concurrency
bash tests/load_test.sh 100 5
```

### 5. Explore the Dashboards

1. Open **Grafana** at http://localhost:3000 → login with `admin` / `admin`
2. Navigate to **Dashboards** → **Observability** folder
3. Open **"Service Health — Golden Signals"** to see traffic, latency, and error rates
4. Open **"Business KPIs — Orders & Payments"** to see order and payment metrics

### Shutdown

```bash
docker-compose down
```

---

## 📡 API Reference

### Create Order

```http
POST /api/v1/orders/
Content-Type: application/json

{
  "product_id": 101,
  "quantity": 2
}
```

**Response (success):**
```json
{
  "status": "success",
  "order": {
    "product_id": 101,
    "quantity": 2,
    "id": "a1b2c3d4",
    "status": "Saved"
  }
}
```

### Health Check

```http
GET /health
```

### Prometheus Metrics

```http
GET /metrics
```

---

## 🔭 Observability Features

### 1. Structured Logging

Every log line is emitted as a **JSON object** to stdout, making logs machine-readable and queryable.

**Example log output:**
```json
{
  "timestamp": "2026-07-19T09:00:00.123456+00:00",
  "log_level": "info",
  "message": "Order a1b2c3d4 created successfully",
  "service_name": "ecommerce-api",
  "correlation_id": "550e8400-e29b-41d4-a716-446655440000",
  "trace_id": "0af7651916cd43dd8448eb211c80319c",
  "span_id": "b7ad6b7169203331"
}
```

**Required fields**: `timestamp`, `log_level`, `message`, `service_name`, `correlation_id`, `trace_id`, `span_id`

### 2. Distributed Tracing

Traces are generated using **OpenTelemetry** and exported to **Jaeger** via OTLP HTTP.

**Trace tree for a single order request:**
```
POST /api/v1/orders/              ← Auto-instrumented (FastAPI)
  └── Service.ProcessPayment      ← Manual span
       └── GET httpbin.org/...    ← Auto-instrumented (HTTPX, traceparent injected)
  └── Repository.SaveOrder        ← Manual span
  └── Worker.SendConfirmationEmail ← Manual span (background job)
```

**Sampling**: Configured with `TraceIdRatioBased(0.15)` — only 15% of traces are sampled, reducing overhead in high-traffic scenarios while maintaining statistical visibility.

### 3. Metrics

Exposed via `GET /metrics` in **Prometheus exposition format**.

| Metric | Type | Labels |
|--------|------|--------|
| `http_requests_total` | Counter | method, endpoint, http_status |
| `http_request_duration_seconds` | Histogram | method, endpoint |
| `orders_created_total` | Counter | — |
| `payment_failures_total` | Counter | — |

**Exemplars**: Histogram observations include `TraceID` exemplars, enabling clickable links from Grafana latency graphs directly to the corresponding Jaeger trace.

---

## 🔗 Correlation ID Propagation Strategy

A **correlation ID** (UUID) ties all logs, spans, and background jobs from a single user request together. Here is how it flows:

### Incoming Request

1. The `context_middleware` intercepts every HTTP request
2. It reads the `X-Correlation-ID` header, or generates a new UUID
3. The ID is stored in a Python **`contextvars.ContextVar`** — this automatically propagates through all async/await calls without polluting function signatures

### Within the Application

```
Request Middleware
  │ sets correlation_id_var = UUID
  ▼
Controller (create_order)
  │ correlation_id_var automatically available
  ▼
Service (process_payment)
  │ correlation_id_var automatically available
  │ HTTPX auto-injects traceparent header on outbound call
  ▼
Repository (save_order_in_db)
  │ correlation_id_var automatically available
  ▼
emit_log() ← reads correlation_id_var.get() + OTel trace/span IDs
```

### Crossing the Async Boundary (Background Worker)

When dispatching the background email job, the correlation ID **cannot** rely on `contextvars` alone (the background task runs in a new async context). Instead:

1. **Extract**: `current_id = correlation_id_var.get()` in the controller
2. **Pass**: `background_tasks.add_task(send_confirmation_email, order_id, current_id)`
3. **Re-inject**: Inside the worker: `token = correlation_id_var.set(parent_correlation_id)`

This ensures background worker logs share the **same correlation ID** as the originating request.

### External HTTP Calls

The `HTTPXClientInstrumentor` automatically injects the **W3C `traceparent` header** into all outgoing HTTP requests, enabling cross-service trace propagation.

---

## 📊 Grafana Dashboards

Two pre-built dashboards are auto-provisioned on startup:

### Dashboard 1: Service Health — Golden Signals

| Panel | PromQL Query |
|-------|-------------|
| Request Rate | `sum(rate(http_requests_total[1m])) by (endpoint)` |
| P95 Latency | `histogram_quantile(0.95, sum(rate(http_request_duration_seconds_bucket[1m])) by (le, endpoint))` |
| Error Rate (%) | `sum(rate(http_requests_total{http_status=~"5.."}[1m])) / sum(rate(http_requests_total[1m])) * 100` |
| Requests by Status | `sum(rate(http_requests_total[1m])) by (http_status)` |

### Dashboard 2: Business KPIs — Orders & Payments

| Panel | PromQL Query |
|-------|-------------|
| Total Orders (stat) | `orders_created_total` |
| Total Failures (stat) | `payment_failures_total` |
| Failure Ratio (gauge) | `payment_failures_total / (orders_created_total + payment_failures_total) * 100` |
| Orders Rate (time-series) | `rate(orders_created_total[1m])` |
| Failures Rate (time-series) | `rate(payment_failures_total[1m])` |

---

## 🧪 Testing & Validation

### Automated Verification

```bash
bash tests/verify_stack.sh
```

This script validates:
- API health endpoint responds with 200
- `/metrics` endpoint is reachable
- `http_requests_total` metric present
- `http_request_duration_seconds` metric present
- `orders_created_total` metric present
- `payment_failures_total` metric present
- Counters increment after a test request

### Load Testing

```bash
# Default: 100 requests, 5 concurrent
bash tests/load_test.sh

# Custom: 500 requests, 10 concurrent
bash tests/load_test.sh 500 10
```

### Validating Trace Propagation

1. Send a request with a known correlation ID:
   ```bash
   curl -X POST http://localhost:8080/api/v1/orders/ \
     -H "Content-Type: application/json" \
     -H "x-correlation-id: test-trace-001" \
     -d '{"product_id": 42, "quantity": 1}'
   ```

2. Check application logs:
   ```bash
   docker-compose logs api | grep "test-trace-001"
   ```

3. Verify all log lines for that request share the same `correlation_id` and `trace_id` but unique `span_id` values.

4. Open **Jaeger** (http://localhost:16686), select service `ecommerce-api`, and find the trace.

### Measuring Latency Overhead

To measure the performance impact of instrumentation:

1. Run load test with the default 15% sampling:
   ```bash
   bash tests/load_test.sh 200 10
   ```
   Check P95 latency in the Grafana Golden Signals dashboard.

2. Change `OTEL_SAMPLING_RATE=0.0` in `.env`, rebuild, and re-run.

3. Compare P95 values — instrumentation overhead should be below 10%.

---

## 🎬 Tracing a Request — End-to-End Demo

> **Video Demo**: [YOUR_UNLISTED_VIDEO_LINK_HERE]
>
> _A 2-5 minute unlisted video demonstrating how to trace a request from the API gateway to the database using Grafana dashboards and Jaeger trace views._

### Steps shown in the demo:

1. **Send a request** via `curl` with a custom correlation ID
2. **Open Grafana** → Golden Signals dashboard → observe the latency spike
3. **Click an exemplar** on the P95 latency graph → opens directly in Jaeger
4. **Inspect the trace tree** in Jaeger — see the full span hierarchy from HTTP ingress → payment service → external call → database → background worker
5. **Cross-reference logs** — `docker-compose logs api | grep <trace_id>` shows all structured JSON log lines for that exact request

---

## 📁 Project Structure

```
ecommerce-Observability/
├── app/
│   ├── main.py               # Application: controller, service, repository, worker
│   ├── logger.py              # Structured JSON logger with OTel context
│   ├── metrics.py             # Prometheus metric definitions
│   ├── Dockerfile             # Container build instructions
│   └── requirements.txt       # Python dependencies
├── observability/
│   ├── prometheus.yml         # Prometheus scrape configuration
│   └── grafana/
│       ├── dashboards/        # Auto-provisioned dashboard JSONs
│       │   ├── service_health_golden_signals.json
│       │   └── business_kpis.json
│       └── provisioning/
│           ├── datasources/
│           │   └── datasources.yml    # Prometheus + Jaeger data sources
│           └── dashboards/
│               └── dashboards.yml     # Dashboard provider config
├── tests/
│   ├── verify_stack.sh        # Automated verification script
│   └── load_test.sh           # Load generation script
├── docker-compose.yaml        # Multi-container orchestration
├── .env.example               # Environment variable template
├── .env                       # Active environment variables (gitignored)
├── submission.json            # Automated evaluation config
├── ARCHITECTURE.md            # Detailed architecture & data flow diagrams
└── README.md                  # This file
```

---

## ⚙️ Configuration

All configurable values are externalized via environment variables. See [.env.example](.env.example) for the full list.

| Variable | Default | Description |
|----------|---------|-------------|
| `SERVICE_NAME` | `ecommerce-api` | Service name in logs and traces |
| `OTEL_EXPORTER_OTLP_TRACES_ENDPOINT` | `http://jaeger:4318/v1/traces` | Jaeger OTLP endpoint |
| `OTEL_SAMPLING_RATE` | `0.15` | Trace sampling rate (0.0 to 1.0) |
| `PAYMENT_GATEWAY_URL` | `https://httpbin.org/delay/1` | Mock payment gateway URL |
| `GF_SECURITY_ADMIN_USER` | `admin` | Grafana admin username |
| `GF_SECURITY_ADMIN_PASSWORD` | `admin` | Grafana admin password |

---

## 🔧 Troubleshooting

### Spans are disconnected in Jaeger

- Ensure `HTTPXClientInstrumentor().instrument()` is called before making HTTP requests
- Verify the `traceparent` header is present on outbound requests
- Check that `TraceIdRatioBased` sampler is not dropping the trace you are looking for (try setting `OTEL_SAMPLING_RATE=1.0` temporarily)

### Prometheus shows no data

- Verify the target in `prometheus.yml` uses the Docker service name (`api:8080`), not `localhost:8080`
- Check Prometheus targets page: http://localhost:9090/targets — the `ecommerce-api` job should show status `UP`

### Grafana dashboards are empty

- Wait 30-60 seconds after starting the stack for Prometheus to collect initial data
- Run the load test to generate traffic: `bash tests/load_test.sh`
- Verify data sources are configured: Grafana → Settings → Data Sources

### Background worker logs don't have correlation ID

- Ensure the correlation ID is extracted **before** dispatching the background task
- The worker must explicitly re-inject the ID via `correlation_id_var.set(parent_id)`

---

