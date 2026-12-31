param([string]$PythonExecutable)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$backend = Join-Path $root 'backend'
$frontend = Join-Path $root 'frontend'
$environment = Join-Path $root '.env'
$venvPython = Join-Path $backend '.venv\Scripts\python.exe'

if (-not (Test-Path -LiteralPath $environment)) {
    $passwordBytes = New-Object byte[] 24
    $random = [Security.Cryptography.RandomNumberGenerator]::Create()
    try { $random.GetBytes($passwordBytes) } finally { $random.Dispose() }
    $password = [BitConverter]::ToString($passwordBytes).Replace('-', '').ToLowerInvariant()
    $settings = (Get-Content -LiteralPath (Join-Path $root '.env.example') -Raw).Replace(
        'replace-with-a-local-password', $password
    )
    New-Item -ItemType File -Path $environment -Value $settings | Out-Null
}

Push-Location $root
try {
    & docker compose up -d --wait
    if ($LASTEXITCODE -ne 0) { throw 'Docker Compose could not start the local services.' }

    if (-not (Test-Path -LiteralPath $venvPython)) {
        if ($PythonExecutable) {
            & $PythonExecutable -m venv (Join-Path $backend '.venv')
        } else {
            & py -3.12 -m venv (Join-Path $backend '.venv')
        }
        if ($LASTEXITCODE -ne 0) { throw 'Python 3.12 virtual environment setup failed.' }
    }

    Push-Location $backend
    try {
        & $venvPython -m pip install -r requirements.lock
        if ($LASTEXITCODE -ne 0) { throw 'Backend dependency installation failed.' }
        & $venvPython -m alembic upgrade head
        if ($LASTEXITCODE -ne 0) { throw 'The PostgreSQL migration failed.' }
    } finally {
        Pop-Location
    }

    Push-Location $frontend
    try {
        & npm.cmd ci --no-audit --no-fund
        if ($LASTEXITCODE -ne 0) { throw 'Frontend dependency installation failed.' }
    } finally {
        Pop-Location
    }
} finally {
    Pop-Location
}
