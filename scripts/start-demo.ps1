param(
    [switch]$Mock,
    [switch]$ReuseInfrastructure,
    [switch]$Build
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$backend = Join-Path $root 'backend'
$frontend = Join-Path $root 'frontend'
$python = Join-Path $backend '.venv\Scripts\python.exe'
$next = Join-Path $frontend 'node_modules\next\dist\bin\next'
$state = Join-Path $root '.local\demo-run'
$manifest = Join-Path $state 'processes.json'
$node = (Get-Command node.exe).Source
$launched = @()
$oldAssistant = $env:ASSISTANT_PROVIDER
$oldWorkflow = $env:WORKFLOW_PROVIDER
$oldBackend = $env:BACKEND_URL

if (Test-Path -LiteralPath $manifest) { throw 'Run scripts\stop-demo.ps1 to clear the previous launch first.' }
foreach ($path in @($python, $next, (Join-Path $root '.env'))) {
    if (-not (Test-Path -LiteralPath $path)) { throw 'Set up the local .env and locked dependencies first. See README.md.' }
}
foreach ($port in @(3000, 8000)) {
    if (Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue) {
        throw "Port $port already has a listener. Identify it before starting Project 2."
    }
}

function Start-DemoProcess($name, $file, $parameters, $workdir) {
    $process = Start-Process -FilePath $file -ArgumentList $parameters -WorkingDirectory $workdir -WindowStyle Hidden `
        -RedirectStandardOutput (Join-Path $state "$name.log") -RedirectStandardError (Join-Path $state "$name.err.log") -PassThru
    $startTicks = $process.StartTime.ToUniversalTime().Ticks.ToString()
    return [pscustomobject]@{ Name = $name; Id = $process.Id; StartTicks = $startTicks }
}

try {
    if (-not $ReuseInfrastructure) {
        Push-Location $root
        try {
            & docker compose --profile meetings up -d --wait
            if ($LASTEXITCODE -ne 0) { throw 'Compose startup failed. Check Docker Desktop and the project port mappings.' }
        } finally { Pop-Location }
    }
    $env:ASSISTANT_PROVIDER = if ($Mock) { 'mock' } else { 'ollama' }
    $env:WORKFLOW_PROVIDER = 'mock'
    $env:BACKEND_URL = 'http://127.0.0.1:8000'
    Push-Location $backend
    try {
        & $python -m alembic upgrade head
        if ($LASTEXITCODE -ne 0) { throw 'Database migration failed.' }
        & $python -c "from app.settings import Settings; from app.download_whisper import MODEL_FILES; import httpx; s=Settings(); assert all((s.whisper_model_dir / name).is_file() for name in MODEL_FILES), 'Cache Whisper before the demo'; assert all((s.embedding_model_dir / name).is_file() for name in ('model.onnx', 'tokenizer.json')), 'Cache MiniLM before the demo'; assert s.assistant_provider == 'mock' or s.llm_ollama_model in {m['name'] for m in httpx.get(s.llm_ollama_url + '/api/tags', timeout=5, trust_env=False).raise_for_status().json()['models']}, 'Start Ollama and load the configured local model first'"
        if ($LASTEXITCODE -ne 0) { throw 'Required local AI service or model files are missing. See docs/troubleshooting.md.' }
    } finally { Pop-Location }
    if ($Build -or -not (Test-Path -LiteralPath (Join-Path $frontend '.next\BUILD_ID'))) {
        Push-Location $frontend
        try {
            & npm.cmd run build
            if ($LASTEXITCODE -ne 0) { throw 'Next.js production build failed.' }
        } finally { Pop-Location }
    }
    New-Item -ItemType Directory -Force -Path $state | Out-Null
    $launched += Start-DemoProcess 'api' $python '-m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log' $backend
    $launched += Start-DemoProcess 'worker' $python '-u -m app.meeting_worker' $backend
    $launched += Start-DemoProcess 'frontend' $node 'node_modules/next/dist/bin/next start --hostname 127.0.0.1 --port 3000' $frontend
    ConvertTo-Json -InputObject $launched | Set-Content -LiteralPath $manifest -Encoding utf8
    & (Join-Path $PSScriptRoot 'check-health.ps1') -WaitSeconds 40
    foreach ($item in $launched) {
        if (-not (Get-Process -Id $item.Id -ErrorAction SilentlyContinue)) { throw "Demo process $($item.Name) exited. Check its logs." }
    }
    Write-Host 'Project 2 is ready at http://127.0.0.1:3000'
} catch {
    foreach ($item in $launched) {
        $process = Get-Process -Id $item.Id -ErrorAction SilentlyContinue
        if ($process -and $process.StartTime.ToUniversalTime().Ticks.ToString() -eq $item.StartTicks) {
            Stop-Process -Id $item.Id
        }
    }
    if ($launched.Count -and (Test-Path -LiteralPath $manifest)) { Remove-Item -LiteralPath $manifest }
    throw
} finally {
    $env:ASSISTANT_PROVIDER = $oldAssistant
    $env:WORKFLOW_PROVIDER = $oldWorkflow
    $env:BACKEND_URL = $oldBackend
}
