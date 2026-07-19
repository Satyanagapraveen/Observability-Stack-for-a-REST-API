# Architecture — E-Commerce Observability Stack

## System Overview

This project implements a **production-grade observability stack** for an E-Commerce REST API using the three pillars of observability: **Structured Logging**, **Distributed Tracing**, and **Metrics**. All components are containerized and orchestrated with Docker Compose.

---

## Architecture Diagram

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                          DOCKER NETWORK (observability_net)                 │
│                                                                             │
│  ┌──────────────────────────────────────────────────────────┐               │
│  │              E-Commerce API  (:8080)                     │               │
│  │                                                          │               │
│  │   ┌──────────────┐    ┌──────────────┐    ┌──────────┐  │                │
│  │   │  Controller   │───▶│   Service     │───▶│Repository│                │             
│  │   │  (FastAPI     │    │  (Payment     │    │(In-Memory│  │              │
│  │   │   Router)     │    │   Logic)      │    │  DB)     │  │              │
│  │   └──────────────┘    └──────┬───────┘    └──────────┘  │                │
│  │          │                   │                    │       │              │
│  │          │                   │ HTTP (traceparent) │       │              │
│  │          │                   ▼                    │       │              │
│  │          │         ┌──────────────────┐           │       │              │
│  │          │         │  Background      │           │       │              │
│  │          │         │  Worker (Email)   │           │       │             │
│  │          │         └──────────────────┘           │       │              │
│  │          │                                        │       │              │
│  │   GET /metrics ◀──── Prometheus Client ◀──────────┘       │             │
│  └─────┬──────────────────────┬──────────────────────────────┘              │
│         │                      │                                            │
│         │ Scrapes /metrics     │ OTLP (HTTP :4318)                          │
│         │ every 5s             │                                            │
│         ▼                      ▼                                            │
│  ┌──────────────┐      ┌──────────────┐                                     │
│  │  Prometheus   │      │   Jaeger      │                                   │
│  │  (:9090)      │      │  (:16686 UI)  │                                   │
│  │               │      │  (:4318 OTLP) │                                   │
│  │  Time-series  │      │               │                                   │
│  │  metrics DB   │      │  Trace store  │                                   │
│  └───────┬───────┘      └───────┬───────┘                                   │
│          │                      │                                           │
│          │  Data Source          │  Data Source                             │
│          ▼                      ▼                                           │
│  ┌─────────────────────────────────────┐                                    │
│  │           Grafana (:3000)           │                                    │
│  │                                     │                                    │
│  │  ┌───────────────┐ ┌─────────────┐ │                                     │
│  │  │ Golden Signals │ │Business KPIs│ │                                    │
│  │  │  Dashboard     │ │  Dashboard  │ │                                    │
│  │  └───────────────┘ └─────────────┘ │                                     │
│  └─────────────────────────────────────┘                                    │
│                                                                             │
└─────────────────────────────────────────────────────────────────────────────┘
                    │
                    │ HTTP (traceparent header)
                    ▼
        ┌───────────────────────┐
        │  External Environment │
        │                       │
        │  httpbin.org/delay/1  │
        │  (Mock Payment API)   │
        └───────────────────────┘
```

---

## Data Flow Details

### 1. Traces (OpenTelemetry → Jaeger)

```
Request ──▶ FastAPI Auto-Span ──▶ Service.ProcessPayment (manual span)
                                       │
                                       ├──▶ HTTPX Auto-Span (external call, traceparent injected)
                                       │
                                       └──▶ Repository.SaveOrder (manual span)
                                                 │
                                                 └──▶ Worker.SendConfirmationEmail (manual span)

All spans exported via OTLP HTTP ──▶ Jaeger (:4318/v1/traces)
```

| Component | Span Name | Instrumentation |
|-----------|-----------|-----------------|
| HTTP Gateway | `POST /api/v1/orders/` | Auto (FastAPIInstrumentor) |
| Payment Service | `Service.ProcessPayment` | Manual (tracer.start_as_current_span) |
| External HTTP | `GET https://httpbin.org/...` | Auto (HTTPXClientInstrumentor) |
| Database | `Repository.SaveOrder` | Manual |
| Background Job | `Worker.SendConfirmationEmail` | Manual |

**Sampling**: `TraceIdRatioBased(0.15)` — 15% of traces are sampled to balance visibility with overhead.

---

### 2. Metrics (Prometheus Client → Prometheus → Grafana)

```
HTTP Request ──▶ Metrics Middleware ──▶ prometheus_client counters/histograms
                                              │
                                              ▼
                                        GET /metrics ◀── Prometheus scrapes every 5s
                                                              │
                                                              ▼
                                                         Grafana queries via PromQL
```

| Metric | Type | Labels | Purpose |
|--------|------|--------|---------|
| `http_requests_total` | Counter | method, endpoint, http_status | Traffic volume & error rates |
| `http_request_duration_seconds` | Histogram | method, endpoint | Latency distribution (P50/P95/P99) |
| `orders_created_total` | Counter | — | Business KPI: successful orders |
| `payment_failures_total` | Counter | — | Business KPI: payment gateway failures |

**Exemplars**: Histogram observations include a `TraceID` exemplar, enabling Grafana to link a latency data point directly to its Jaeger trace.

---

### 3. Structured Logs (Application → stdout)

```
Application Code ──▶ emit_log() ──▶ JSON to stdout ──▶ Docker log driver
                          │
                          ├── timestamp (ISO 8601)
                          ├── log_level
                          ├── message
                          ├── service_name (from $SERVICE_NAME env)
                          ├── correlation_id (from contextvars)
                          ├── trace_id (from OTel active span)
                          └── span_id (from OTel active span)
```

**Context Propagation Strategy**:

| Boundary | Mechanism |
|----------|-----------|
| Request → Controller → Service → Repository | Python `contextvars.ContextVar` — automatic propagation within async context |
| Service → External HTTP call | W3C `traceparent` header auto-injected by `HTTPXClientInstrumentor` |
| Request → Background Worker | `correlation_id` explicitly extracted and passed in job payload, re-injected via `contextvars` in the worker |

---

## Port Mappings

| Service | Internal Port | Host Port | Purpose |
|---------|---------------|-----------|---------|
| API | 8080 | 8080 | REST API + `/metrics` endpoint |
| Prometheus | 9090 | 9090 | Metrics time-series database |
| Grafana | 3000 | 3000 | Dashboard visualization |
| Jaeger | 16686 | 16686 | Trace UI |
| Jaeger OTLP | 4318 | 4318 | OTLP HTTP receiver |

---

## Environment Variables

All configurable values are injected via environment variables (see `.env.example`):

| Variable | Default | Used By |
|----------|---------|---------|
| `SERVICE_NAME` | `ecommerce-api` | API (logger + OTel resource) |
| `OTEL_EXPORTER_OTLP_TRACES_ENDPOINT` | `http://jaeger:4318/v1/traces` | API (trace export) |
| `OTEL_SAMPLING_RATE` | `0.15` | API (probabilistic sampler) |
| `PAYMENT_GATEWAY_URL` | `https://httpbin.org/delay/1` | API (mock payment call) |
| `GF_SECURITY_ADMIN_USER` | `admin` | Grafana |
| `GF_SECURITY_ADMIN_PASSWORD` | `admin` | Grafana |
