# PowerShell helper to verify Grafana, Prometheus, and API health

$GrafanaPort = if ($env:GRAFANA_PORT) { $env:GRAFANA_PORT } else { '13000' }
$ApiPort = if ($env:API_PORT) { $env:API_PORT } else { '18000' }
$GrafanaUrl = "http://127.0.0.1:$GrafanaPort"
$ApiUrl = "http://127.0.0.1:$ApiPort"
$GrafanaUser = 'admin'
$GrafanaPass = 'dev-grafana-change-me'

Write-Host "Checking Grafana health..."
try {
    $creds = "{0}:{1}" -f $GrafanaUser, $GrafanaPass
    $b = [System.Convert]::ToBase64String([System.Text.Encoding]::ASCII.GetBytes($creds))
    $hdr = @{ Authorization = "Basic $b" }
    $h = Invoke-WebRequest "$GrafanaUrl/api/health" -Headers $hdr -UseBasicParsing -ErrorAction Stop
    Write-Host "Grafana health status:" $h.StatusCode
} catch {
    Write-Host "Grafana health check failed: $_"
}

Write-Host "Listing Grafana datasources..."
try {
    $ds = Invoke-WebRequest "$GrafanaUrl/api/datasources" -Headers $hdr -UseBasicParsing -ErrorAction Stop
    $ds.Content | ConvertFrom-Json | Select-Object name, type, url | Format-Table
} catch {
    Write-Host "Grafana datasource list failed: $_"
}

Write-Host "Checking API health and metrics..."
try {
    $apiHealth = Invoke-WebRequest "$ApiUrl/health" -UseBasicParsing -ErrorAction Stop
    Write-Host "API /health:" $apiHealth.StatusCode
} catch {
    Write-Host "API /health failed: $_"
}

try {
    $metrics = Invoke-WebRequest "$ApiUrl/metrics" -UseBasicParsing -ErrorAction Stop
    $metrics.Content.Split("`n") | Select-Object -First 20 | ForEach-Object { Write-Host $_ }
} catch {
    Write-Host "API /metrics failed: $_"
}
