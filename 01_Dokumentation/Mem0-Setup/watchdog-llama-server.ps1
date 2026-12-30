# Mem0 llama-server Watchdog - NEU, 23.10.2026
#
# DREI BEDINGUNGEN (vom User festgelegt):
#
#   1. Hermes AUS  -> SOFORT runter. VRAM frei. Kein Countdown, kein Timer.
#   2. Hermes AN   -> Stack laeuft. VRAM bleibt belegt.
#   3. Stack bleibt an, solange Hermes an ist. Beim naechsten Ausschalten
#      von Hermes faellt er sofort wieder.
#
# Ausdruecklich NICHT enthalten (Ursache der Fehlfunktionen am
# 23.10.2026, 14:30-15:34):
#   - KEIN Mutex. Er haengte nach einem Abschuss fest (0xC000013A) und
#     blockierte jeden weiteren Start. Ein haengender Mutex ist schlimmer
#     als zwei Instanzen.
#   - KEIN RestartOnFailure am Task. Der Task startet genau einmal beim Logon.
#   - KEIN Stack-Autostart hier. Der Stack startet ueber mem0-server.ps1
#     -Action start, aufgerufen von Hermes/mem0_search.
#   - KEIN break. Der Watchdog beendet sich nie selbst.
#
# Ueberlebensfaehigkeit: Der Prozess darf NICHT in der interaktiven
# Electron-Sitzung haengen, sonst beendet Electron ihn beim Schliessen von
# Hermes, bevor er Zustand 1 sehen kann (Fehler vom 23.10.2026, 14:34:
# Log endete bei Check #40, kein #41). Gestartet wird er deshalb ueber
# watchdog-start.vbs (wscript, wie Hermes_Gateway.vbs).
#
# Diese Datei ist bewusst ASCII. Umlaute in PowerShell-Strings brechen
# den Parser, wenn die Datei nicht UTF-8-mit-BOM ist.

param(
    [int]$CheckIntervalSec = 3,       # Reaktionszeit auf "Hermes AUS"
    [int]$Port            = 50260    # LLM-Port als Lebenszeichen des Stacks
)

# Pfade relativ zum Benutzerprofil bzw. Skriptordner - kein Person-Pfad im Repo.
$LogFile = Join-Path $env:USERPROFILE '.unsloth\studio\logs\watchdog.log'
$Setup   = Join-Path $PSScriptRoot 'mem0-server.ps1'
$GuardVbs = Join-Path $PSScriptRoot 'mem0-deps-guard.vbs'
$logDir  = Split-Path $LogFile -Parent

if (-not (Test-Path $Setup)) {
    # KEIN throw: eine unbehandelte Ausnahme beendet das Skript sofort und
    # laesst die Log-Datei bei 0 Bytes zurueck (genau das am 23.10.2026,
    # 15:48). Fehlender Stack ist ein Zustand, kein Todesgrund.
    Write-Host "WARNUNG: mem0-server.ps1 fehlt: $Setup"
}

if (-not (Test-Path $logDir)) { New-Item -ItemType Directory -Path $logDir -Force | Out-Null }

function Log-Msg {
    param([string]$Message)
    $line = "[$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')] $Message"
    # try/catch: ein Log-Fehler darf den Watchdog nie beenden.
    try { Add-Content -Path $LogFile -Value $line -ErrorAction Stop } catch { }
}

function Test-HermesRunning {
    # NUR die Desktop-App. Der Gateway ist ein eigener Scheduled Task
    # (Hermes_Gateway) und laeuft als Waise weiter, wenn die Electron-App
    # beendet ist. Zaehlt man ihn mit, sieht "Hermes AUS" nie statt und
    # die VRAM bleibt liegen - Fehler vom 23.10.2026, 09:40-14:21.
    return (@(Get-Process -Name 'Hermes' -ErrorAction SilentlyContinue).Count -gt 0)
}

function Test-StackRunning {
    try {
        $c = New-Object System.Net.Sockets.TcpClient
        $c.Connect("127.0.0.1", $Port)
        $c.Close()
        return $true
    } catch {
        return $false
    }
}

function Get-VramMiB {
    try {
        $v = (nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits 2>$null) | Out-String
        if ($v -match '([\d.]+)') { return [int][double]$Matches[1] }
    } catch { }
    return -1
}

function Stop-Stack {
    $procs = @(Get-Process -Name 'llama-server' -ErrorAction SilentlyContinue)
    if ($procs.Count -eq 0) {
        Log-Msg "Hermes AUS, kein llama-server (VRAM bereits frei)."
        return
    }
    $before = Get-VramMiB
    Log-Msg "Hermes AUS: beende $($procs.Count) llama-server (VRAM $before MiB)..."
    $procs | Stop-Process -Force -ErrorAction SilentlyContinue
    Start-Sleep -Seconds 2
    $rest  = @(Get-Process -Name 'llama-server' -ErrorAction SilentlyContinue).Count
    $after = Get-VramMiB
    if ($rest -gt 0) {
        Log-Msg "WARN: $rest llama-server noch aktiv. VRAM $after MiB."
    } else {
        Log-Msg "OK: VRAM frei, $before MiB auf $after MiB. Bleibt so bis Hermes wieder laeuft."
    }
}

# EINMAL je Hermes-Start: pruefen, ob die Datenbank laeuft und die mem0-
# Treiber in der aktiven Plugin-Env vollstaendig sind; fehlt etwas, wird
# es repariert. Fire-and-forget ueber den VBS-Wrapper (kein Fenster).
function Start-StartupCheck {
    if (-not (Test-Path $GuardVbs)) {
        Log-Msg "Startup-Check: $GuardVbs fehlt - uebersprungen."
        return
    }
    Log-Msg "Hermes AN: Startup-Check (Datenbank + mem0-Treiber) laeuft."
    try {
        Start-Process -FilePath 'wscript.exe' `
            -ArgumentList "//B //Nologo `"$GuardVbs`"" `
            -WindowStyle Hidden
    } catch {
        Log-Msg "Startup-Check nicht startbar: $($_.Exception.Message)"
    }
}

# false = fuer den aktuellen Hermes-Start noch nicht geprueft.
$startupChecked = $false

Log-Msg "=== Watchdog NEU gestartet (Check ${CheckIntervalSec}s) ==="

$wasUp    = $null
$startTry = Get-Date

function Start-Stack {
    # Bedingung 2: Hermes an, aber der Stack ist aus (VRAM wurde beim
    # Ausschalten freigegeben) -> wieder hochfahren.
    # Ohne das bleibt das Modell nach jedem Ausschalten aus dem RAM.
    # mem0_search startet NICHTS (plugins/mem0), deshalb passiert es hier.
    Log-Msg "Hermes AN, Stack aus -> starte Mem0-Stack (Cold-Start ca. 45s)..."
    try {
        Start-Process -FilePath 'powershell.exe' `
            -ArgumentList "-ExecutionPolicy Bypass -WindowStyle Hidden -File `"$Setup`" -Action start" `
            -WindowStyle Hidden
    } catch {
        Log-Msg "Start fehlgeschlagen: $($_.Exception.Message)"
    }
}

while ($true) {
    # try/catch: ein Fehler beendet ein PowerShell-Skript sofort, auch in
    # while($true). Genau daran ist der alte Watchdog mehrfach gestorben,
    # ohne eine Zeile im Log zu hinterlassen.
    try {
        $hermesUp = Test-HermesRunning
        $stackUp  = Test-StackRunning

        if (-not $hermesUp) {
            $startTry = Get-Date
            # Hermes ist aus -> beim naechsten Start wird wieder geprueft.
            $startupChecked = $false
            if ($stackUp) {
                Stop-Stack
            } elseif ($wasUp -ne $false) {
                Log-Msg "Hermes AUS, Stack laeuft nicht, VRAM frei. Warte auf Hermes."
            }
            $wasUp = $false
        } else {
            # EINMAL je Hermes-Start: Datenbank + mem0-Treiber pruefen.
            if (-not $startupChecked) {
                $startupChecked = $true
                Start-StartupCheck
            }
            if (-not $stackUp) {
                # Bedingung 2: Stack fehlt und Hermes laeuft -> hochfahren.
                # $startTry verhindert Mehrfachstarts alle 3 s, falls der
                # Cold-Start laenger dauert oder fehlschlaegt.
                $waited = [int]((Get-Date) - $startTry).TotalSeconds
                if ($waited -ge 10) {
                    Start-Stack
                    $startTry = Get-Date
                } elseif ($wasUp -ne $true) {
                    Log-Msg "Hermes AN, Stack laeuft nicht (Port $Port zu). Starte in $((10 - $waited))s."
                }
            } else {
                if ($wasUp -ne $true) {
                    Log-Msg "Hermes AN, Stack laeuft (Port $Port). VRAM bleibt belegt."
                }
                $startTry = Get-Date
            }
            $wasUp = $true
        }
    } catch {
        Log-Msg "Fehler im Check: $($_.Exception.Message) - weiter."
    }
    Start-Sleep -Seconds $CheckIntervalSec
}