param(
    [switch]$InstallDeps
)

$ErrorActionPreference = "Stop"

$projectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$backendDir = Join-Path $projectRoot "Backend"
$frontendDir = Join-Path $projectRoot "Frontend"
$installDepsLiteral = if ($InstallDeps) { '$true' } else { '$false' }

if (-not (Test-Path -LiteralPath $backendDir)) {
    throw "Backend folder not found at: $backendDir"
}

if (-not (Test-Path -LiteralPath $frontendDir)) {
    throw "Frontend folder not found at: $frontendDir"
}

$backendCommand = @'
Set-Location -LiteralPath '__BACKEND_DIR__'
$InstallDeps = __INSTALL_DEPS__
if (Test-Path '.\.venv\Scripts\Activate.ps1') {
    . '.\.venv\Scripts\Activate.ps1'
} elseif (Test-Path '.\venv\Scripts\Activate.ps1') {
    . '.\venv\Scripts\Activate.ps1'
}
if ($InstallDeps) {
    pip install -r requirements.txt
}
Write-Host 'Starting backend: http://localhost:5000' -ForegroundColor Cyan
python app.py
'@

$backendCommand = $backendCommand.Replace('__BACKEND_DIR__', $backendDir.Replace("'", "''"))
$backendCommand = $backendCommand.Replace('__INSTALL_DEPS__', $installDepsLiteral)

$frontendCommand = @'
Set-Location -LiteralPath '__FRONTEND_DIR__'
$InstallDeps = __INSTALL_DEPS__
if ($InstallDeps) {
    npm install
}
Write-Host 'Starting frontend: http://localhost:5173' -ForegroundColor Cyan
npm run dev
'@

$frontendCommand = $frontendCommand.Replace('__FRONTEND_DIR__', $frontendDir.Replace("'", "''"))
$frontendCommand = $frontendCommand.Replace('__INSTALL_DEPS__', $installDepsLiteral)

Start-Process powershell -ArgumentList @(
    "-NoExit",
    "-ExecutionPolicy", "Bypass",
    "-Command", $backendCommand
)

Start-Process powershell -ArgumentList @(
    "-NoExit",
    "-ExecutionPolicy", "Bypass",
    "-Command", $frontendCommand
)

Write-Host "Launched backend and frontend in separate terminals." -ForegroundColor Green
Write-Host "Backend:  http://localhost:5000"
Write-Host "Frontend: http://localhost:5173"
