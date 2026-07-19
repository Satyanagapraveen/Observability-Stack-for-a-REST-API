#!/bin/bash

echo "Starting Observability Stack Verification..."

# Define the base URL (adjust if your docker mapping differs)
BASE_URL="http://localhost:8080"

# 1. Check if the API is responding with Status 200
# We use /metrics here as we know it's a configured GET endpoint.
echo "Checking API health on port 8080..."
HTTP_STATUS=$(curl -s -o /dev/null -w "%{http_code}" "$BASE_URL/metrics")

if [ "$HTTP_STATUS" -ne 200 ]; then
  echo "❌ FAILED: API is not responding with 200 on port 8080. (Got: $HTTP_STATUS)"
  exit 1
fi
echo "✅ SUCCESS: API is responding (Status 200)."

# 2. Fetch the /metrics endpoint and grep for required metrics
echo "Fetching /metrics to verify custom metrics..."
METRICS_PAYLOAD=$(curl -s "$BASE_URL/metrics")

# Check for http_requests_total
if echo "$METRICS_PAYLOAD" | grep -q "http_requests_total"; then
  echo "✅ SUCCESS: http_requests_total metric found."
else
  echo "❌ FAILED: http_requests_total metric missing."
  exit 1
fi

# Check for orders_created_total
if echo "$METRICS_PAYLOAD" | grep -q "orders_created_total"; then
  echo "✅ SUCCESS: orders_created_total metric found."
else
  echo "❌ FAILED: orders_created_total metric missing."
  exit 1
fi

echo "🎉 All automated checks passed successfully! Exiting with status 0."
exit 0