param(
    [switch]$StartCompose = $false,
    [int]$VitalsCount = 100,
    [int]$VitalsIntervalMs = 50,
    [int]$AlertCount = 3
)

$GrafanaPort = if ($env:GRAFANA_PORT) { $env:GRAFANA_PORT } else { '13000' }
$ApiPort = if ($env:API_PORT) { $env:API_PORT } else { '18000' }
$KafkaPort = if ($env:KAFKA_PORT) { $env:KAFKA_PORT } else { '29093' }

$GrafanaUrl = "http://127.0.0.1:$GrafanaPort"
$ApiUrl = "http://127.0.0.1:$ApiPort"
$KafkaBootstrap = "localhost:$KafkaPort"

$GrafanaUser = if ($env:GRAFANA_ADMIN_USER) { $env:GRAFANA_ADMIN_USER } else { 'admin' }
$GrafanaPass = if ($env:GRAFANA_ADMIN_PASSWORD) { $env:GRAFANA_ADMIN_PASSWORD } else { 'dev-grafana-change-me' }

function Get-BasicHeader {
    param(
        [string]$User,
        [string]$Pass
    )

    $creds = "{0}:{1}" -f $User, $Pass
    $base64 = [System.Convert]::ToBase64String([System.Text.Encoding]::ASCII.GetBytes($creds))
    return @{ Authorization = "Basic $base64" }
}

$Headers = Get-BasicHeader -User $GrafanaUser -Pass $GrafanaPass

if ($StartCompose) {
    Write-Host "Starting full Docker Compose stack..."
    docker compose up -d
}

Write-Host "Restarting Grafana to apply provisioning..."
docker compose restart grafana

Write-Host "Waiting for Grafana health..."
$Healthy = $false
for ($i = 0; $i -lt 40; $i++) {
    try {
        $response = Invoke-WebRequest "$GrafanaUrl/api/health" -Headers $Headers -UseBasicParsing -ErrorAction Stop
        if ($response.StatusCode -eq 200) {
            $Healthy = $true
            break
        }
    } catch {
        Start-Sleep -Seconds 3
    }
}

if (-not $Healthy) {
    Write-Host "Grafana did not become healthy in time"
    exit 1
}

Write-Host "Grafana healthy."
Write-Host "Checking Grafana datasources..."
$DataSources = Invoke-RestMethod -Uri "$GrafanaUrl/api/datasources" -Headers $Headers -ErrorAction Stop
$PrometheusDatasource = $DataSources | Where-Object { $_.type -eq 'prometheus' -or $_.name -match 'Prometheus' }

if ($PrometheusDatasource) {
    Write-Host "Prometheus datasource present: $($PrometheusDatasource.name) (uid $($PrometheusDatasource.uid))"
} else {
    Write-Host "Prometheus datasource not found"
}

$Dashboards = @(
    @{ uid = 'd2-system-monitoring'; file = 'infra/grafana/dashboards/system-monitoring.json' },
    @{ uid = 'd2-healthcare-monitoring'; file = 'infra/grafana/dashboards/healthcare-monitoring.json' }
)

foreach ($Dashboard in $Dashboards) {
    $Uid = $Dashboard.uid
    $File = $Dashboard.file
    try {
        Invoke-RestMethod -Uri "$GrafanaUrl/api/dashboards/uid/$Uid" -Headers $Headers -ErrorAction Stop | Out-Null
        Write-Host "Dashboard $Uid already exists."
    } catch {
        Write-Host "Dashboard $Uid missing - importing from $File"
        if (-not (Test-Path $File)) {
            Write-Host "File $File not found in repo"
            continue
        }

        $Raw = Get-Content -Raw -Path $File
        try {
            $DashboardJson = ConvertFrom-Json $Raw -ErrorAction Stop
        } catch {
            Write-Host "Failed to parse $File as JSON"
            continue
        }

        $Body = @{ dashboard = $DashboardJson; overwrite = $true } | ConvertTo-Json -Depth 20
        try {
            $Import = Invoke-RestMethod -Uri "$GrafanaUrl/api/dashboards/db" -Method Post -Headers $Headers -Body $Body -ContentType 'application/json' -ErrorAction Stop
            Write-Host "Imported dashboard ${Uid}: $($Import.slug)"
        } catch {
            Write-Host "Failed to import dashboard ${Uid}: $_"
        }
    }
}

$Python = (Get-Command python -ErrorAction SilentlyContinue).Source
if (-not $Python) {
    $Python = (Get-Command python3 -ErrorAction SilentlyContinue).Source
}

if (-not $Python) {
    Write-Host "Python not found on PATH - can't run producer scripts."
} else {
    $VitalsScript = 'infra/grafana/test/produce_sample_vitals.py'
    $AlertsScript = 'infra/grafana/test/generate_alerts.py'
    $VitalsIntervalSeconds = [math]::Round($VitalsIntervalMs / 1000, 3)

    if (Test-Path $VitalsScript) {
        Write-Host "Starting vitals producer ($VitalsCount messages)..."
        & $Python $VitalsScript --count $VitalsCount --interval $VitalsIntervalSeconds --bootstrap $KafkaBootstrap
        Write-Host "Vitals producer finished."
    } else {
        Write-Host "$VitalsScript not found"
    }

    if (Test-Path $AlertsScript) {
        Write-Host "Generating $AlertCount alert messages..."
        & $Python $AlertsScript --count $AlertCount --bootstrap $KafkaBootstrap
        Write-Host "Alert producer finished."
    } else {
        Write-Host "$AlertsScript not found"
    }
}

Write-Host "Fetching API metrics (snippets)..."
try {
    $Metrics = Invoke-RestMethod -Uri "$ApiUrl/metrics" -UseBasicParsing -ErrorAction Stop
    $Lines = $Metrics -split "`n"
    $Interesting = $Lines | Where-Object { $_ -match 'd2_vitals_received_total|d2_vitals_rejected_total|d2_alerts_emitted_total|d2_api_requests_total|d2_api_errors_total' }
    if ($Interesting) {
        $Interesting | ForEach-Object { Write-Host $_ }
    } else {
        Write-Host "No interesting metrics found in first pass"
    }
} catch {
    Write-Host "Failed to fetch API metrics: $_"
}

Write-Host "Full Grafana + dashboard verification completed. Review Grafana UI at $GrafanaUrl."
