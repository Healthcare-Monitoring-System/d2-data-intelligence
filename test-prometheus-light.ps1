# Test Prometheus Light Version Setup (PowerShell)
# Simplified health checks for essential metrics

Write-Host "=== Prometheus Light Version Health Check ===" -ForegroundColor Cyan
Write-Host ""

# Test 1: Backend health
Write-Host "1. Testing Backend /health endpoint..." -ForegroundColor Yellow
try {
  $response = Invoke-WebRequest -Uri "http://localhost:8000/health" -UseBasicParsing
  if ($response.StatusCode -eq 200) {
    Write-Host "✅ Backend /health: OK" -ForegroundColor Green
    Write-Host "   $($response.Content | ConvertFrom-Json | ConvertTo-Json)" -ForegroundColor Gray
  }
} catch {
  Write-Host "❌ Backend /health not accessible" -ForegroundColor Red
}
Write-Host ""

# Test 2: Backend metrics
Write-Host "2. Testing Backend /metrics endpoint..." -ForegroundColor Yellow
try {
  $response = Invoke-WebRequest -Uri "http://localhost:8000/metrics" -UseBasicParsing
  if ($response.StatusCode -eq 200) {
    $content = $response.Content -split "`n" | Select-Object -First 20
    if ($content -match "http_requests_total|http_request_duration_seconds") {
      Write-Host "✅ Backend metrics: Found essential metrics" -ForegroundColor Green
      Write-Host "   Sample output:" -ForegroundColor Gray
      foreach ($line in ($content | Where-Object { $_ -and $_ -notmatch "^#" } | Select-Object -First 5)) {
        Write-Host "   $line" -ForegroundColor Gray
      }
    }
  }
} catch {
  Write-Host "❌ Backend metrics not accessible" -ForegroundColor Red
}
Write-Host ""

# Test 3: Prometheus UI
Write-Host "3. Testing Prometheus web UI..." -ForegroundColor Yellow
try {
  $response = Invoke-WebRequest -Uri "http://localhost:19091" -UseBasicParsing -SkipHttpErrorCheck
  if ($response.StatusCode -eq 200) {
    Write-Host "✅ Prometheus UI: http://localhost:19091" -ForegroundColor Green
  } else {
    Write-Host "⚠️  Prometheus returned HTTP $($response.StatusCode)" -ForegroundColor Yellow
  }
} catch {
  Write-Host "❌ Prometheus not accessible" -ForegroundColor Red
}
Write-Host ""

# Test 4: Prometheus targets
Write-Host "4. Checking Prometheus targets..." -ForegroundColor Yellow
try {
  $response = Invoke-WebRequest -Uri "http://localhost:19091/api/v1/targets" -UseBasicParsing
  if ($response.StatusCode -eq 200) {
    $data = $response.Content | ConvertFrom-Json
    $activeCount = @($data.data.activeTargets).Count
    Write-Host "✅ Prometheus targets: $activeCount active" -ForegroundColor Green
    foreach ($target in $data.data.activeTargets) {
      Write-Host "   Job: $($target.labels.job) -> $($target.discoveredLabels.instance)" -ForegroundColor Gray
    }
  }
} catch {
  Write-Host "❌ Prometheus targets API failed" -ForegroundColor Red
}
Write-Host ""

# Test 5: Grafana
Write-Host "5. Testing Grafana web UI..." -ForegroundColor Yellow
try {
  $response = Invoke-WebRequest -Uri "http://localhost:13000" -UseBasicParsing -SkipHttpErrorCheck
  if ($response.StatusCode -eq 200 -or $response.StatusCode -eq 302) {
    Write-Host "✅ Grafana: http://localhost:13000" -ForegroundColor Green
  } else {
    Write-Host "⚠️  Grafana returned HTTP $($response.StatusCode)" -ForegroundColor Yellow
  }
} catch {
  Write-Host "❌ Grafana not accessible" -ForegroundColor Red
}
Write-Host ""

# Test 6: Docker status
Write-Host "6. Docker Compose services status..." -ForegroundColor Yellow
try {
  $services = docker compose ps --services 2>$null
  $monitoring = $services | Where-Object { $_ -match "prometheus|grafana" }
  if ($monitoring) {
    Write-Host "✅ Monitoring services found:" -ForegroundColor Green
    $monitoring | ForEach-Object { Write-Host "   - $_" -ForegroundColor Gray }
  } else {
    Write-Host "⚠️  Monitoring services not found" -ForegroundColor Yellow
  }
} catch {
  Write-Host "⚠️  Docker check failed" -ForegroundColor Yellow
}
Write-Host ""

Write-Host "=== Summary ===" -ForegroundColor Cyan
Write-Host "Light Version Features:" -ForegroundColor Cyan
Write-Host "  📊 8 essential metrics (vs 20+ in full version)" -ForegroundColor Gray
Write-Host "  📅 5 day data retention (vs 15 days)" -ForegroundColor Gray
Write-Host "  ⏱️  30s scrape interval (vs 15s)" -ForegroundColor Gray
Write-Host "  💾 Reduced memory: ~256MB each for Prometheus & Grafana" -ForegroundColor Gray
Write-Host "  ✨ All functionality maintained with lower storage footprint" -ForegroundColor Gray
