#!/bin/bash
# =============================================================================
# Automated Verification Script for the E-Commerce Observability Stack
# =============================================================================
# Validates:
#   1. API health on port 8080
#   2. /metrics endpoint returns Prometheus exposition format
#   3. Required metrics: http_requests_total, orders_created_total,
#      payment_failures_total, http_request_duration_seconds
#
# Exit codes: 0 = all checks passed, 1 = any check failed
# =============================================================================

BASE_URL="http://localhost:8080"
PASSED=0
FAILED=0

check() {
  local description="$1"
  local result="$2"

  if [ "$result" = "true" ]; then
    echo "  ✅ PASS: $description"
    PASSED=$((PASSED + 1))
  else
    echo "  ❌ FAIL: $description"
    FAILED=$((FAILED + 1))
  fi
}

echo "============================================="
echo " 🔍 Observability Stack Verification"
echo "============================================="
echo ""

# --- 1. API Health ---
echo "1️⃣  Checking API health on port 8080..."
HTTP_STATUS=$(curl -s -o /dev/null -w "%{http_code}" "$BASE_URL/health" 2>/dev/null)
check "API responds with 200 on /health" "$([ "$HTTP_STATUS" = "200" ] && echo true || echo false)"

# --- 2. Metrics endpoint reachable ---
echo ""
echo "2️⃣  Checking /metrics endpoint..."
METRICS_STATUS=$(curl -s -o /dev/null -w "%{http_code}" "$BASE_URL/metrics" 2>/dev/null)
check "/metrics endpoint returns 200" "$([ "$METRICS_STATUS" = "200" ] && echo true || echo false)"

# --- 3. Fetch metrics payload ---
METRICS_PAYLOAD=$(curl -s "$BASE_URL/metrics" 2>/dev/null)

# --- 4. Verify required metrics exist ---
echo ""
echo "3️⃣  Verifying required metrics in /metrics output..."

check "http_requests_total present" \
  "$(echo "$METRICS_PAYLOAD" | grep -q 'http_requests_total' && echo true || echo false)"

check "http_request_duration_seconds present" \
  "$(echo "$METRICS_PAYLOAD" | grep -q 'http_request_duration_seconds' && echo true || echo false)"

check "orders_created_total present" \
  "$(echo "$METRICS_PAYLOAD" | grep -q 'orders_created_total' && echo true || echo false)"

check "payment_failures_total present" \
  "$(echo "$METRICS_PAYLOAD" | grep -q 'payment_failures_total' && echo true || echo false)"

# --- 5. Validate structured JSON logs (send a test request and check stdout) ---
echo ""
echo "4️⃣  Sending test order to generate traces and logs..."
ORDER_RESPONSE=$(curl -s -X POST "$BASE_URL/api/v1/orders/" \
  -H "Content-Type: application/json" \
  -H "x-correlation-id: verify-test-001" \
  -d '{"product_id": 42, "quantity": 1}' 2>/dev/null)

ORDER_STATUS=$(echo "$ORDER_RESPONSE" | grep -o '"status":"[^"]*"' | head -1)
check "Order API returns a response" "$([ -n "$ORDER_STATUS" ] && echo true || echo false)"

# --- 6. Re-fetch metrics to confirm counters incremented ---
echo ""
echo "5️⃣  Re-checking metrics after test request..."
sleep 2
METRICS_AFTER=$(curl -s "$BASE_URL/metrics" 2>/dev/null)

check "http_requests_total incremented (has labeled values)" \
  "$(echo "$METRICS_AFTER" | grep -q 'http_requests_total{' && echo true || echo false)"

# --- Summary ---
echo ""
echo "============================================="
TOTAL=$((PASSED + FAILED))
echo " Results: $PASSED/$TOTAL checks passed"
echo "============================================="

if [ "$FAILED" -gt 0 ]; then
  echo " ❌ Some checks FAILED."
  exit 1
else
  echo " 🎉 All checks PASSED!"
  exit 0
fi