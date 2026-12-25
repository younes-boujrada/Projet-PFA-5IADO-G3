<#
.SYNOPSIS
  One-click launcher for Casa Fjib on Windows.

.DESCRIPTION
  Checks Python 3.11+ and Node.js 18+, creates .venv and installs dependencies on
  first run, copies .env.example to .env, starts the backend (uvicorn) and the
  frontend (Vite), waits for both to answer, then opens the planner in the default
  browser. Ctrl+C stops the servers started by this window.

.PARAMETER NoBrowser
  Do not open the planner in the default browser.

.PARAMETER BackendPort
  Port for the FastAPI backend (default 8000).

.PARAMETER FrontendPort
  Preferred port for the Vite dev server (default 5173; the next free port is used).

.PARAMETER ExitAfterSeconds
  For automated smoke tests: stop the servers and exit after N seconds.
#>
param(
    [switch]$NoBrowser,
    [ValidateRange(1, 65535)][int]$BackendPort = 8000,
    [ValidateRange(1, 65535)][int]$FrontendPort = 5173,
    [ValidateRange(0, 86400)][int]$ExitAfterSeconds = 0
)

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $Root

function Write-Step([string]$Message) { Write-Host "`n== $Message ==" -ForegroundColor Cyan }
function Write-Ok([string]$Message) { Write-Host "  [OK] $Message" -ForegroundColor Green }
function Write-Warn([string]$Message) { Write-Host "  [!] $Message" -ForegroundColor Yellow }
function Fail([string]$Message) {
    Write-Host "`n[ERREUR] $Message" -ForegroundColor Red
    exit 1
}

function Test-Http([string]$Url, [int]$TimeoutSec = 2) {
    try {
        $r = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec $TimeoutSec -ErrorAction Stop
        return [pscustomobject]@{
            Ok      = ($r.StatusCode -ge 200 -and $r.StatusCode -lt 400)
            Content = [string]$r.Content
        }
    } catch {
        return [pscustomobject]@{ Ok = $false; Content = '' }
    }
}

function Test-BackendHealthy([int]$Port) {
    $r = Test-Http ("http://127.0.0.1:{0}/health" -f $Port)
    if (-not $r.Ok) { return $false }
    try {
        $j = $r.Content | ConvertFrom-Json
        return ($j.status -eq 'ok')
    } catch {
        return $false
    }
}

function Test-FrontendCasaFjib([int]$Port) {
    $r = Test-Http ("http://localhost:{0}/" -f $Port)
    return ($r.Ok -and ($r.Content -match 'Casa Fjib'))
}

function Test-PortListening([int]$Port) {
    return [bool](Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue)
}

function Show-LogTail([string]$Path, [int]$Lines = 25) {
    if (Test-Path -LiteralPath $Path) {
        Write-Host "--- dernieres lignes de $Path ---" -ForegroundColor DarkGray
        Get-Content -LiteralPath $Path -Tail $Lines -ErrorAction SilentlyContinue | ForEach-Object {
            Write-Host "  $_" -ForegroundColor DarkGray
        }
        Write-Host "---" -ForegroundColor DarkGray
    }
}

function Show-LocationStatus {
    $locKey = 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\location'
    if (-not (Test-Path $locKey)) { return }
    $master = (Get-ItemProperty -Path $locKey -ErrorAction SilentlyContinue).Value
    $npKey = Join-Path $locKey 'NonPackaged'
    $npMachine = (Get-ItemProperty -Path $npKey -ErrorAction SilentlyContinue).Value
    $userKey = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\location\NonPackaged'
    $npUser = (Get-ItemProperty -Path $userKey -ErrorAction SilentlyContinue).Value
    $desktopAllowed = ($npMachine -eq 'Allow') -or ($npUser -eq 'Allow')

    if ($master -eq 'Allow' -and $desktopAllowed) {
        Write-Ok "Localisation Windows activee (services de localisation + applications de bureau)."
    } else {
        Write-Warn "Localisation Windows desactivee : 'Utiliser ma position actuelle' restera approximative (+/-5 km) ou indisponible."
        Write-Host "       Activez-la en un clic : double-cliquez sur fix-location.bat (invite UAC)." -ForegroundColor Yellow
        Write-Host "       Ou : Parametres > Confidentialite et securite > Localisation (services + applications de bureau), Wi-Fi active." -ForegroundColor Yellow
    }

    $wifi = @(Get-NetAdapter -Physical -ErrorAction SilentlyContinue | Where-Object {
        $_.InterfaceDescription -match 'Wi-?Fi|Wireless|WLAN|802\.11'
    })
    if ($wifi.Count -eq 0) {
        Write-Warn "Aucun adaptateur Wi-Fi detecte : seule une position IP (+/-5 km) est possible sur ce PC."
    } else {
        Write-Ok "Adaptateur Wi-Fi detecte (localisation Wi-Fi possible si le Wi-Fi est active)."
    }
}

function Find-SystemPython {
    $candidates = @(
        @{ Exe = 'py'; Prefix = @('-3.12') },
        @{ Exe = 'py'; Prefix = @('-3.13') },
        @{ Exe = 'py'; Prefix = @('-3.11') },
        @{ Exe = 'py'; Prefix = @('-3') },
        @{ Exe = 'python'; Prefix = @() },
        @{ Exe = 'python3'; Prefix = @() }
    )
    foreach ($c in $candidates) {
        $cmd = Get-Command $c.Exe -ErrorAction SilentlyContinue
        if (-not $cmd) { continue }
        try {
            $probeArgs = @($c.Prefix) + @('-c', 'import sys; print("%d.%d" % sys.version_info[:2])')
            $out = & $c.Exe @probeArgs 2>$null
            if ($LASTEXITCODE -eq 0 -and "$out".Trim() -match '^(\d+)\.(\d+)$') {
                if ([int]$Matches[1] -eq 3 -and [int]$Matches[2] -ge 11) { return $c }
            }
        } catch { }
    }
    return $null
}

function Get-FrontendPort([int]$Preferred) {
    if (-not (Test-PortListening $Preferred)) { return $Preferred }
    for ($p = $Preferred + 1; $p -lt $Preferred + 20; $p++) {
        if (-not (Test-PortListening $p)) { return $p }
    }
    return $Preferred
}

# ---------------------------------------------------------------------------
# 1. Node.js check first (fail fast before any long Python install)
# ---------------------------------------------------------------------------
$nodeCmd = Get-Command node -ErrorAction SilentlyContinue
$npmCmd = Get-Command npm -ErrorAction SilentlyContinue
if (-not $nodeCmd -or -not $npmCmd) {
    Fail "Node.js 18+ introuvable. Installez la version LTS depuis https://nodejs.org/ puis relancez start.bat."
}
$nodeExe = $nodeCmd.Source
$nodeVersion = (& $nodeExe --version) -replace '^v', ''
if ($nodeVersion -notmatch '^(\d+)\.' -or [int]$Matches[1] -lt 18) {
    Fail "Node.js $nodeVersion detecte ; Node.js 18+ requis. Installez la version LTS depuis https://nodejs.org/."
}
Write-Ok "Node.js v$nodeVersion"

# ---------------------------------------------------------------------------
# 2. Python environment + backend dependencies
# ---------------------------------------------------------------------------
$venvDir = Join-Path $Root '.venv'
$venvPython = Join-Path $venvDir 'Scripts\python.exe'
if (-not (Test-Path -LiteralPath $venvPython)) {
    Write-Step "Creation de l'environnement Python (.venv)"
    $launcher = Find-SystemPython
    if (-not $launcher) {
        Fail "Python 3.11+ introuvable. Installez Python 3.12 depuis https://www.python.org/downloads/ (cochez 'Add python.exe to PATH') puis relancez start.bat."
    }
    $venvArgs = @($launcher.Prefix) + @('-m', 'venv', $venvDir)
    & $launcher.Exe @venvArgs
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $venvPython)) {
        Fail "Impossible de creer .venv. Supprimez le dossier .venv s'il provient d'un autre PC, puis relancez start.bat."
    }
    Write-Ok "Environnement Python cree."
}

$requirements = Join-Path $Root 'backend\requirements.txt'
$reqHash = (Get-FileHash -Algorithm SHA256 -LiteralPath $requirements).Hash.ToLowerInvariant()
$reqMarker = Join-Path $venvDir '.casafjib-requirements.sha256'
$reqCurrent = ''
if (Test-Path -LiteralPath $reqMarker) { $reqCurrent = (Get-Content -LiteralPath $reqMarker -Raw).Trim() }
if ($reqCurrent -ne $reqHash) {
    Write-Step "Installation des dependances Python (peut prendre plusieurs minutes au premier lancement)"
    & $venvPython -m pip install --disable-pip-version-check --upgrade pip
    & $venvPython -m pip install --disable-pip-version-check -r $requirements
    if ($LASTEXITCODE -ne 0) {
        Fail "Echec de pip install. Verifiez la connexion Internet, puis relancez start.bat."
    }
    Set-Content -LiteralPath $reqMarker -Value $reqHash -Encoding ascii
    Write-Ok "Dependances Python pretes."
} else {
    Write-Ok "Dependances Python deja installees."
}

# ---------------------------------------------------------------------------
# 3. .env (optional API keys)
# ---------------------------------------------------------------------------
$envFile = Join-Path $Root '.env'
if (-not (Test-Path -LiteralPath $envFile)) {
    Copy-Item -LiteralPath (Join-Path $Root '.env.example') -Destination $envFile
    Write-Ok "Fichier .env cree depuis .env.example (cles API optionnelles)."
}

# ---------------------------------------------------------------------------
# 4. Frontend dependencies
# ---------------------------------------------------------------------------
$frontendDir = Join-Path $Root 'frontend'
$lockFile = Join-Path $frontendDir 'package-lock.json'
$lockHash = (Get-FileHash -Algorithm SHA256 -LiteralPath $lockFile).Hash.ToLowerInvariant()
$nodeModules = Join-Path $frontendDir 'node_modules'
$nmMarker = Join-Path $nodeModules '.casafjib-package-lock.sha256'
$nmCurrent = ''
if (Test-Path -LiteralPath $nmMarker) { $nmCurrent = (Get-Content -LiteralPath $nmMarker -Raw).Trim() }
if (-not (Test-Path -LiteralPath $nodeModules) -or $nmCurrent -ne $lockHash) {
    Write-Step "Installation des dependances frontend (npm ci)"
    Push-Location -LiteralPath $frontendDir
    try {
        & cmd.exe /d /c 'npm ci --no-audit --no-fund'
        $npmExit = $LASTEXITCODE
    } finally {
        Pop-Location
    }
    if ($npmExit -ne 0) {
        Fail "Echec de npm ci. Verifiez la connexion Internet, puis relancez start.bat."
    }
    $lockHash = (Get-FileHash -Algorithm SHA256 -LiteralPath $lockFile).Hash.ToLowerInvariant()
    Set-Content -LiteralPath $nmMarker -Value $lockHash -Encoding ascii
    Write-Ok "Dependances frontend pretes."
} else {
    Write-Ok "Dependances frontend deja installees."
}

# ---------------------------------------------------------------------------
# 5. Start servers and wait until both answer
# ---------------------------------------------------------------------------
$logsDir = Join-Path $Root 'logs'
New-Item -ItemType Directory -Force -Path $logsDir | Out-Null
$backendUrl = "http://127.0.0.1:$BackendPort"
$started = @()

try {
    $backendExisting = Test-BackendHealthy $BackendPort
    if ($backendExisting) {
        Write-Ok "Backend deja en cours sur $backendUrl (reutilise)."
    } else {
        if (Test-PortListening $BackendPort) {
            Fail "Le port $BackendPort est deja utilise par un autre programme. Fermez-le ou relancez avec : start.bat -BackendPort 8010"
        }
        Write-Step "Demarrage du backend (port $BackendPort)"
        $backendLog = Join-Path $logsDir 'backend.log'
        Remove-Item -LiteralPath $backendLog -Force -ErrorAction SilentlyContinue
        $backendCmd = '/d /c ""{0}" -m uvicorn backend.main:app --port {1} > "{2}" 2>&1"' -f $venvPython, $BackendPort, $backendLog
        $backendProc = Start-Process -FilePath 'cmd.exe' -ArgumentList $backendCmd -WorkingDirectory $Root -WindowStyle Hidden -PassThru
        $started += @{ Name = 'Backend'; Process = $backendProc; Log = $backendLog }

        $deadline = (Get-Date).AddSeconds(120)
        $healthy = $false
        while ((Get-Date) -lt $deadline) {
            if ($backendProc.HasExited) { break }
            if (Test-BackendHealthy $BackendPort) { $healthy = $true; break }
            Start-Sleep -Milliseconds 700
        }
        if (-not $healthy) {
            Show-LogTail $backendLog
            Fail "Le backend n'a pas demarre sur $backendUrl. Voir $backendLog."
        }
        Write-Ok "Backend pret : $backendUrl/health"
    }

    $frontendExisting = Test-FrontendCasaFjib $FrontendPort
    $frontPort = $FrontendPort
    if ($frontendExisting) {
        Write-Ok "Frontend deja en cours sur http://localhost:$frontPort (reutilise)."
    } else {
        if (Test-PortListening $FrontendPort) {
            $frontPort = Get-FrontendPort $FrontendPort
            Write-Warn "Port $FrontendPort occupe par un autre programme : utilisation du port $frontPort."
        }
        Write-Step "Demarrage du frontend (port $frontPort)"
        $viteBin = Join-Path $frontendDir 'node_modules\vite\bin\vite.js'
        if (-not (Test-Path -LiteralPath $viteBin)) {
            Fail "Vite est introuvable dans frontend\node_modules. Supprimez frontend\node_modules puis relancez start.bat."
        }
        $frontendLog = Join-Path $logsDir 'frontend.log'
        Remove-Item -LiteralPath $frontendLog -Force -ErrorAction SilentlyContinue
        $env:PFA_API_URL = $backendUrl
        try {
            $frontendCmd = '/d /c ""{0}" "{1}" --port {2} --strictPort > "{3}" 2>&1"' -f $nodeExe, $viteBin, $frontPort, $frontendLog
            $frontendProc = Start-Process -FilePath 'cmd.exe' -ArgumentList $frontendCmd -WorkingDirectory $frontendDir -WindowStyle Hidden -PassThru
        } finally {
            Remove-Item Env:PFA_API_URL -ErrorAction SilentlyContinue
        }
        $started += @{ Name = 'Frontend'; Process = $frontendProc; Log = $frontendLog }

        $deadline = (Get-Date).AddSeconds(60)
        $frontUp = $false
        while ((Get-Date) -lt $deadline) {
            if ($frontendProc.HasExited) { break }
            if (Test-FrontendCasaFjib $frontPort) { $frontUp = $true; break }
            Start-Sleep -Milliseconds 500
        }
        if (-not $frontUp) {
            Show-LogTail $frontendLog
            Fail "Le frontend n'a pas demarre sur le port $frontPort. Voir $frontendLog."
        }
        Write-Ok "Frontend pret : http://localhost:$frontPort"
    }

    $plannerUrl = "http://localhost:$frontPort/#planner"
    Write-Host ""
    Write-Host "============================================================" -ForegroundColor DarkCyan
    Write-Host "  Casa Fjib est pret : $plannerUrl" -ForegroundColor White
    Write-Host "  Cliquez sur 'Utiliser ma position actuelle' et autorisez" -ForegroundColor Gray
    Write-Host "  le navigateur (et Windows/macOS si demande)." -ForegroundColor Gray
    Write-Host "  Logs : logs\backend.log, logs\frontend.log" -ForegroundColor DarkGray
    Write-Host "============================================================" -ForegroundColor DarkCyan
    Show-LocationStatus

    if (-not $NoBrowser) {
        try { Start-Process $plannerUrl | Out-Null } catch { Write-Warn "Impossible d'ouvrir le navigateur automatiquement : ouvrez $plannerUrl" }
    }

    if ($backendExisting -and $frontendExisting) {
        Write-Host "`nLes deux serveurs etaient deja en cours ; cette fenetre peut etre fermee." -ForegroundColor DarkGray
        exit 0
    }

    if ($ExitAfterSeconds -gt 0) {
        Write-Host "`nArret automatique dans $ExitAfterSeconds s..." -ForegroundColor DarkGray
        Start-Sleep -Seconds $ExitAfterSeconds
    } else {
        Write-Host "`nAppuyez sur Ctrl+C pour arreter Casa Fjib." -ForegroundColor DarkGray
        while ($true) {
            $stopped = $false
            foreach ($s in $started) {
                if ($s.Process.HasExited) {
                    Write-Warn "$($s.Name) s'est arrete (voir $($s.Log))."
                    $stopped = $true
                }
            }
            if ($stopped) { break }
            Start-Sleep -Milliseconds 800
        }
    }
} finally {
    foreach ($s in $started) {
        if ($s.Process -and -not $s.Process.HasExited) {
            & taskkill.exe /PID $s.Process.Id /T /F 2>$null | Out-Null
        }
    }
    if ($started.Count -gt 0) {
        Write-Host "`nServeurs arretes." -ForegroundColor DarkGray
    }
}
