# One-command installer & launcher for AI Limits Monitor (Windows 10/11 PowerShell).
# Zero external Python dependencies (Python 3.10+ stdlib only).
$ErrorActionPreference = "Stop"

$RepoUrl    = if ($env:AI_LIMITS_REPO_URL)    { $env:AI_LIMITS_REPO_URL }    else { "https://github.com/bernhard-b-at/ai-limits-dashboard" }
$Branch     = if ($env:AI_LIMITS_BRANCH)      { $env:AI_LIMITS_BRANCH }      else { "main" }
$InstallDir = if ($env:AI_LIMITS_INSTALL_DIR) { $env:AI_LIMITS_INSTALL_DIR } else { Join-Path $env:LOCALAPPDATA "ai-limits-monitor-app" }
$Port       = if ($env:AI_LIMITS_PORT)        { [int]$env:AI_LIMITS_PORT }   else { 8080 }

function Write-Info($msg) { Write-Host "[AI Limits] $msg" -ForegroundColor Green }
function Write-Warn($msg) { Write-Host "[AI Limits] $msg" -ForegroundColor Yellow }
function Write-Err($msg)  { Write-Host "[AI Limits Error] $msg" -ForegroundColor Red; exit 1 }

# 1. Check Python 3.10+
$PyCmd = $null
$PyPrefix = @()
if (Get-Command py -ErrorAction SilentlyContinue) {
    try {
        & py -3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)" 2>$null
        if ($LASTEXITCODE -eq 0) { $PyCmd = "py"; $PyPrefix = @("-3") }
    } catch {}
}
if (-not $PyCmd -and (Get-Command python -ErrorAction SilentlyContinue)) {
    try {
        & python -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)" 2>$null
        if ($LASTEXITCODE -eq 0) { $PyCmd = "python"; $PyPrefix = @() }
    } catch {}
}
if (-not $PyCmd) {
    Write-Warn "Python 3.10 oder neuer wurde nicht gefunden."
    Write-Warn "Installiere Python einfach mit: winget install Python.Python.3.12"
    Write-Err  "Abbruch: Python 3.10+ erforderlich."
}
$pyVer = & $PyCmd @PyPrefix --version
Write-Info "Verwende $pyVer"

# 2. Download or update repository (git preferred, zip fallback if git missing)
if ((Test-Path (Join-Path $InstallDir ".git")) -and (Get-Command git -ErrorAction SilentlyContinue)) {
    Write-Info "Aktualisiere bestehende Installation in $InstallDir ..."
    try { git -C $InstallDir pull --ff-only origin $Branch } catch { Write-Warn "Git-Update uebersprungen." }
} elseif (Get-Command git -ErrorAction SilentlyContinue) {
    Write-Info "Lade AI Limits Monitor nach $InstallDir ..."
    if (Test-Path $InstallDir) { Remove-Item -Recurse -Force $InstallDir }
    git clone --depth 1 --branch $Branch "$RepoUrl.git" $InstallDir
    if ($LASTEXITCODE -ne 0) { Write-Err "Download via git fehlgeschlagen ($RepoUrl)." }
} else {
    Write-Info "Lade ZIP-Archiv nach $InstallDir (ohne git) ..."
    $tmpZip = Join-Path $env:TEMP "ai-limits-monitor-$PID.zip"
    $tmpDir = Join-Path $env:TEMP "ai-limits-monitor-$PID"
    try {
        Invoke-WebRequest -Uri "$RepoUrl/archive/refs/heads/$Branch.zip" -OutFile $tmpZip -UseBasicParsing
        if (Test-Path $tmpDir) { Remove-Item -Recurse -Force $tmpDir }
        Expand-Archive -Path $tmpZip -DestinationPath $tmpDir -Force
        $inner = Get-ChildItem $tmpDir -Directory | Select-Object -First 1
        if (-not $inner) { Write-Err "Entpacktes Archiv ist leer." }
        if (Test-Path $InstallDir) { Remove-Item -Recurse -Force $InstallDir }
        Move-Item -Path $inner.FullName -Destination $InstallDir
    } finally {
        Remove-Item -Force -ErrorAction SilentlyContinue $tmpZip
        Remove-Item -Recurse -Force -ErrorAction SilentlyContinue $tmpDir
    }
}

Set-Location $InstallDir

# 3. Auto-detect local CLI tokens (Claude Code, Codex, Gemini, Kimi, Grok)
Write-Info "Suche lokale CLI-Anmeldungen (inkl. Windows Credential Manager) ..."
try {
    & $PyCmd @PyPrefix setup_monitor.py --yes --keyring
} catch {
    Write-Warn "Hinweis bei Token-Erkennung – Anbieter koennen jederzeit unter http://127.0.0.1:$Port/settings verwaltet werden."
}

# 4. Start server & open Leitstand in default browser
# (mac_server.py automatically detects an already-running instance or switches to the next free port 8080..8099)
Write-Info "Starte AI Limits Monitor (automatische Portwahl ab $Port) ..."
& $PyCmd @PyPrefix mac_server.py --open
