$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot

function Wait-UntilReady($Name, [scriptblock]$Check, [int]$Seconds) {
    $timer = [Diagnostics.Stopwatch]::StartNew()
    while ($timer.Elapsed.TotalSeconds -lt $Seconds) {
        if (& $Check) { return }
        Start-Sleep -Seconds 1
    }
    throw "$Name did not become ready. Check the server window or Docker Desktop."
}

function Test-Http($Url, $Expected) {
    try {
        $response = Invoke-WebRequest -UseBasicParsing -Uri $Url -TimeoutSec 2
        return $response.Content -match $Expected
    } catch {
        return $false
    }
}

function Test-Listening([int]$Port) {
    $connection = [Net.Sockets.TcpClient]::new()
    try {
        $connection.Connect('127.0.0.1', $Port)
        return $true
    } catch {
        return $false
    } finally {
        $connection.Dispose()
    }
}

function Test-Docker {
    cmd.exe /d /c 'docker info >nul 2>&1'
    return $LASTEXITCODE -eq 0
}

try {
    $backend = Join-Path $PSScriptRoot 'backend'
    $frontend = Join-Path $PSScriptRoot 'frontend'
    $backendUrl = 'http://127.0.0.1:8765/api/health'
    $frontendUrl = 'http://127.0.0.1:5173'

    if (-not (Test-Path -LiteralPath (Join-Path $backend '.venv\Scripts\python.exe'))) {
        throw 'Backend virtual environment is missing.'
    }
    if (-not (Test-Path -LiteralPath (Join-Path $frontend 'node_modules\.bin\vite.cmd'))) {
        throw 'Frontend dependencies are missing. Run npm install in frontend.'
    }
    Get-Command docker.exe, npm.cmd | Out-Null

    if (-not (Test-Docker)) {
        $desktop = Join-Path $env:ProgramFiles 'Docker\Docker\Docker Desktop.exe'
        if (-not (Test-Path -LiteralPath $desktop)) {
            throw 'Docker Desktop is unavailable. Start Docker Desktop and try again.'
        }
        Write-Host 'Starting Docker Desktop...'
        Start-Process -FilePath $desktop -WindowStyle Hidden
        Wait-UntilReady 'Docker Desktop' { Test-Docker } 120
    }

    Write-Host 'Starting PostgreSQL...'
    docker compose up -d db
    if ($LASTEXITCODE -ne 0) { throw 'Docker Compose could not start PostgreSQL.' }
    Wait-UntilReady 'PostgreSQL' {
        cmd.exe /d /c 'docker compose exec -T db pg_isready -h 127.0.0.1 >nul 2>&1'
        $LASTEXITCODE -eq 0
    } 45

    if (-not (Test-Listening 8765)) {
        Start-Process -FilePath powershell.exe -WorkingDirectory $backend -ArgumentList '-NoProfile', '-NoExit', '-Command', '& .\.venv\Scripts\python.exe -m uvicorn main:app --reload --host 127.0.0.1 --port 8765'
    }
    Wait-UntilReady 'TableFlow backend on port 8765' {
        Test-Http $backendUrl '"status"\s*:\s*"ok"'
    } 20

    if (-not (Test-Listening 5173)) {
        Start-Process -FilePath powershell.exe -WorkingDirectory $frontend -ArgumentList '-NoProfile', '-NoExit', '-Command', 'npm.cmd run dev -- --host 127.0.0.1 --port 5173 --strictPort'
    }
    Wait-UntilReady 'TableFlow frontend on port 5173' {
        Test-Http $frontendUrl '<title>TableFlow</title>'
    } 20

    Start-Process $frontendUrl
} catch {
    Write-Host $_.Exception.Message -ForegroundColor Red
    exit 1
}
