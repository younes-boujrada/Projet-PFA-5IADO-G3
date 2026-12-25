<#
.SYNOPSIS
  Enables Windows location services for desktop apps (Chrome, Edge, Firefox) so a
  laptop can hand a precise Wi-Fi/GPS position to Casa Fjib.

.DESCRIPTION
  Double-click fix-location.bat or run this script. It self-elevates (UAC), sets the
  device-wide location consent and desktop-app consent to Allow, starts the
  Geolocation Service (lfsvc), and prints a summary. Safe to run several times.
#>
param(
    [switch]$Elevated,
    [string]$ResultFile = ''
)

$ErrorActionPreference = 'Stop'

if (-not $Elevated) {
    $result = $ResultFile
    if (-not $result) {
        $result = Join-Path $env:TEMP ("casafjib-location-{0}.txt" -f [guid]::NewGuid().ToString('N'))
    }
    $psExe = (Get-Process -Id $PID).Path
    $argLine = "-NoProfile -ExecutionPolicy Bypass -File `"$PSCommandPath`" -Elevated -ResultFile `"$result`""
    try {
        $p = Start-Process -FilePath $psExe -ArgumentList $argLine -Verb RunAs -PassThru -Wait
    } catch {
        Write-Host "Elevation refusee ou impossible : $($_.Exception.Message)" -ForegroundColor Red
        Write-Host "Activez manuellement : Parametres > Confidentialite et securite > Localisation" -ForegroundColor Yellow
        Write-Host "(Services de localisation + applications de bureau), puis gardez le Wi-Fi active." -ForegroundColor Yellow
        exit 1
    }
    if (Test-Path -LiteralPath $result) {
        Get-Content -LiteralPath $result | ForEach-Object { Write-Host $_ }
        Remove-Item -LiteralPath $result -Force -ErrorAction SilentlyContinue
    }
    exit $p.ExitCode
}

# --- Elevated branch -------------------------------------------------------
$lines = New-Object System.Collections.Generic.List[string]
function Add-Result([string]$Text) {
    $lines.Add($Text)
    Write-Host $Text
}

try {
    $hk = 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\location'
    if (-not (Test-Path $hk)) { New-Item -Path $hk -Force | Out-Null }
    $before = (Get-ItemProperty -Path $hk -ErrorAction SilentlyContinue).Value
    Set-ItemProperty -Path $hk -Name Value -Value 'Allow' -Type String -Force

    $np = Join-Path $hk 'NonPackaged'
    if (-not (Test-Path $np)) { New-Item -Path $np -Force | Out-Null }
    $npBefore = (Get-ItemProperty -Path $np -ErrorAction SilentlyContinue).Value
    Set-ItemProperty -Path $np -Name Value -Value 'Allow' -Type String -Force

    # Per-user consent keys (same toggles as Settings); best effort.
    foreach ($userKey in @(
        'HKCU:\Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\location',
        'HKCU:\Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\location\NonPackaged'
    )) {
        if (Test-Path $userKey) {
            Set-ItemProperty -Path $userKey -Name Value -Value 'Allow' -Type String -Force -ErrorAction SilentlyContinue
        }
    }

    $svc = Get-Service -Name lfsvc -ErrorAction Stop
    if ($svc.StartType -eq 'Disabled') {
        Set-Service -Name lfsvc -StartupType Manual -ErrorAction Stop
    }
    if ($svc.Status -eq 'Running') {
        Restart-Service -Name lfsvc -Force -ErrorAction Stop
    } else {
        Start-Service -Name lfsvc -ErrorAction Stop
    }
    $svc.WaitForStatus('Running', [TimeSpan]::FromSeconds(20))
    $svc = Get-Service -Name lfsvc

    $beforeText = if ($null -eq $before -or "$before" -eq '') { '(absent)' } else { "$before" }
    $npBeforeText = if ($null -eq $npBefore -or "$npBefore" -eq '') { '(absent)' } else { "$npBefore" }
    Add-Result "OK - Localisation Windows activee."
    Add-Result ("  HKLM location : {0} -> Allow" -f $beforeText)
    Add-Result ("  HKLM NonPackaged (applications de bureau) : {0} -> Allow" -f $npBeforeText)
    Add-Result ("  Service lfsvc : {0} / {1}" -f $svc.Status, $svc.StartType)
    Add-Result "  Dans Chrome : rechargez la page et autorisez la localisation pour le site."
    Add-Result "  Gardez le Wi-Fi active : c'est lui qui donne une position precise (~20-150 m)."
    $code = 0
} catch {
    Add-Result ("ERREUR : " + $_.Exception.Message)
    $code = 1
}

if ($ResultFile) {
    $lines | Set-Content -LiteralPath $ResultFile -Encoding UTF8
}
exit $code
