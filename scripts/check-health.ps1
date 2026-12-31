param([ValidateRange(0,120)][int]$WaitSeconds = 0)
$ErrorActionPreference = 'Stop'
$deadline = [DateTime]::UtcNow.AddSeconds($WaitSeconds)
do {
    try {
        $api = Invoke-RestMethod -Uri 'http://127.0.0.1:8000/health/ready' -TimeoutSec 3
        $frontend = Invoke-WebRequest -Uri 'http://127.0.0.1:3000/login' -UseBasicParsing -TimeoutSec 3
        if ($frontend.StatusCode -eq 200 -and $api.status -eq 'ready') {
            Write-Host 'FastAPI, PostgreSQL, Qdrant, n8n and the Next.js login page are ready.'
            return
        }
    } catch {}
    if ([DateTime]::UtcNow -lt $deadline) { Start-Sleep -Milliseconds 500 }
} while ([DateTime]::UtcNow -lt $deadline)
throw 'Project 2 is not ready. Open http://127.0.0.1:3000/status or check .local\demo-run logs.'
