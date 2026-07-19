#!/bin/bash
# =============================================================================
# Load Test Script for the E-Commerce Observability Stack
# =============================================================================
# Sends a configurable number of requests to the API to populate Prometheus
# metrics and Jaeger traces with meaningful data.
#
# Usage:
#   bash tests/load_test.sh [TOTAL_REQUESTS] [CONCURRENCY]
#
# Defaults: 100 requests, 5 concurrent
# =============================================================================

BASE_URL="http://localhost:8080"
TOTAL=${1:-100}
CONCURRENCY=${2:-5}

echo "============================================="
echo " 🚀 E-Commerce API — Load Test"
echo "============================================="
echo " Target:       $BASE_URL/api/v1/orders/"
echo " Total Reqs:   $TOTAL"
echo " Concurrency:  $CONCURRENCY"
echo "============================================="

# Check if the API is reachable first
HTTP_STATUS=$(curl -s -o /dev/null -w "%{http_code}" "$BASE_URL/health" 2>/dev/null)
if [ "$HTTP_STATUS" != "200" ]; then
  echo "❌ API is not reachable at $BASE_URL/health (got: $HTTP_STATUS)"
  echo "   Make sure the stack is running: docker-compose up -d"
  exit 1
fi
echo "✅ API is reachable."
echo ""

# Track counters
SUCCESS=0
FAIL=0
TOTAL_TIME=0

send_request() {
  local i=$1
  local start_ms=$(date +%s%N)

  local response
  response=$(curl -s -o /dev/null -w "%{http_code}" \
    -X POST "$BASE_URL/api/v1/orders/" \
    -H "Content-Type: application/json" \
    -H "x-correlation-id: load-test-$(printf '%04d' $i)" \
    -d "{\"product_id\": $((RANDOM % 500 + 1)), \"quantity\": $((RANDOM % 10 + 1))}" \
    2>/dev/null)

  local end_ms=$(date +%s%N)
  local duration_ms=$(( (end_ms - start_ms) / 1000000 ))

  if [ "$response" = "200" ]; then
    echo "  [${i}/${TOTAL}] ✅ 200 OK  (${duration_ms}ms)"
  else
    echo "  [${i}/${TOTAL}] ⚠️  ${response}    (${duration_ms}ms)"
  fi
}

echo "📡 Sending $TOTAL requests..."
echo ""

for ((i=1; i<=TOTAL; i++)); do
  send_request $i &

  # Throttle to the requested concurrency
  if (( i % CONCURRENCY == 0 )); then
    wait
  fi
done

# Wait for any remaining background jobs
wait

echo ""
echo "============================================="
echo " ✅ Load test complete: $TOTAL requests sent"
echo "============================================="
echo ""
echo "📊 View results:"
echo "   Prometheus:  http://localhost:9090"
echo "   Grafana:     http://localhost:3000  (admin / admin)"
echo "   Jaeger:      http://localhost:16686"
echo "   Metrics:     http://localhost:8080/metrics"
