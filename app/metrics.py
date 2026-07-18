from prometheus_client import Counter,Histogram

HTTP_REQUESTS_TOTAL=Counter(
    "http_requests_total",
    "Total number of http requests",
    ["method","endpoint","http_status"]
)
HTTP_REQUEST_DURATION_SECONDS=Histogram(
    "http_request_duration_seconds",
    "HTTP Request Duration In Seconds",
    ["method","endpoint"],
    buckets=[0.01,0.05,0.1,0.5,1.0,5.0]
)
ORDERS_CREATED_TOTAL=Counter(
    "orders_created_total",
    "Total number of orders created Successfully"
)
PAYMENTS_FAILURES_TOTAL=Counter(
    "payments_failures_total",
    "Total number of payments failed mock external payment calls"
)
