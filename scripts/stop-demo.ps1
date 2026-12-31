param([switch]$StopInfrastructure)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$manifest = Join-Path $root '.local\demo-run\processes.json'
if (Test-Path -LiteralPath $manifest) {
    $items = Get-Content -LiteralPath $manifest -Raw | ConvertFrom-Json
    foreach ($item in $items) {
        $process = Get-Process -Id $item.Id -ErrorAction SilentlyContinue
        if ($process -and $item.Name -in @('api', 'worker', 'frontend') -and
            $process.StartTime.ToUniversalTime().Ticks.ToString() -eq $item.StartTicks) {
            Stop-Process -Id $process.Id
        }
    }
    Remove-Item -LiteralPath $manifest
}
if ($StopInfrastructure) {
    Push-Location $root
    try {
        & docker compose --profile meetings stop
        if ($LASTEXITCODE -ne 0) { throw 'Compose did not stop the local services.' }
    } finally { Pop-Location }
}
