#!/bin/bash
# Test Prometheus Light Version Setup
# Simple checks for essential metrics endpoints

echo "=== Prometheus Light Version Health Check ==="
echo ""

# Test 1: Backend health endpoint
echo "1. Testing Backend /health endpoint..."
curl -s http://localhost:8000/health | jq '.' 2>/dev/null || {
  echo "❌ Backend /health not accessible"
  echo "   Make sure backend is running on port 8000"
}
echo ""

# Test 2: Backend metrics endpoint
echo "2. Testing Backend /metrics endpoint..."
METRICS_RESPONSE=$(curl -s http://localhost:8000/metrics 2>&1 | head -20)
if echo "$METRICS_RESPONSE" | grep -q "http_requests_total\|http_request_duration_seconds"; then
  echo "✅ Backend metrics available"
  echo "   Sample metrics:"
  echo "$METRICS_RESPONSE"
else
  echo "❌ Backend metrics not found"
fi
echo ""

# Test 3: Prometheus web UI
echo "3. Testing Prometheus web UI..."
PROM_STATUS=$(curl -s -o /dev/null -w "%{http_code}" http://localhost:19091)
if [ "$PROM_STATUS" = "200" ]; then
  echo "✅ Prometheus web UI accessible (http://localhost:19091)"
else
  echo "❌ Prometheus not accessible (HTTP $PROM_STATUS)"
fi
echo ""

# Test 4: Prometheus API - check targets
echo "4. Checking Prometheus targets..."
TARGETS=$(curl -s http://localhost:19091/api/v1/targets 2>/dev/null)
if echo "$TARGETS" | jq -e '.data' >/dev/null 2>&1; then
  echo "✅ Prometheus targets API working"
  echo "   Active targets:"
  echo "$TARGETS" | jq '.data.activeTargets[] | {job: .labels.job, endpoint: .discoveredLabels.instance}' 2>/dev/null || echo "   (unable to parse)"
else
  echo "❌ Prometheus targets API failed"
fi
echo ""

# Test 5: Grafana
echo "5. Testing Grafana web UI..."
GRAFANA_STATUS=$(curl -s -o /dev/null -w "%{http_code}" http://localhost:13000)
if [ "$GRAFANA_STATUS" = "200" ] || [ "$GRAFANA_STATUS" = "302" ]; then
  echo "✅ Grafana accessible (http://localhost:13000)"
else
  echo "❌ Grafana not accessible (HTTP $GRAFANA_STATUS)"
fi
echo ""

# Test 6: Docker Compose stack status
echo "6. Docker Compose services status..."
docker compose ps --services 2>/dev/null | grep -E "prometheus|grafana|backend" && echo "✅ Services running" || echo "❌ Services check failed"
echo ""

echo "=== Test Complete ==="
echo "Light version metrics:"
echo "  - 8 essential metrics (instead of 20+)"
echo "  - 5 day data retention (instead of 15)"
echo "  - 30s scrape interval (instead of 15s)"
echo "  - Reduced memory: Prometheus 512MB, Grafana 512MB"
