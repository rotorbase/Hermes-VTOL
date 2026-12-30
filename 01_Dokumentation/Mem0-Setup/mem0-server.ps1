# Mem0 + llama-server Start/Stop Helper
# Startet: PostgreSQL (falls nicht), Qwen LLM, Nomic Embedding
# Stoppt: Beide llama-server Prozesse

param(
    [Parameter(Mandatory=$true)]
    [ValidateSet('start', 'stop', 'restart', 'status')]
    [string]$Action
)

$LLM_Port = 50260
$Embed_Port = 50261
# API-Key: aus Umgebungsvariable oder aus der LOKALEN, nicht versionierten
# mem0-config.json. Kein Secret im Repo (public).
$API_Key = $env:MEM0_LLAMA_API_KEY
if (-not $API_Key) {
    $cfgPath = Join-Path $PSScriptRoot 'mem0-config.json'
    if (Test-Path $cfgPath) {
        try {
            $cfg = Get-Content $cfgPath -Raw | ConvertFrom-Json
            $API_Key = $cfg.llm.config.api_key
        } catch {
            Write-Host "WARN: mem0-config.json nicht lesbar - kein API-Key." -ForegroundColor Yellow
        }
    }
}
if (-not $API_Key) { Write-Host "WARN: kein API-Key gefunden (MEM0_LLAMA_API_KEY / mem0-config.json)." -ForegroundColor Yellow }

$BasePath = "$env:USERPROFILE\.unsloth\llama.cpp\build\bin\Release"
$LLM_Model = "$env:USERPROFILE\.cache\huggingface\hub\Qwen3.5-9B-Q4_K_M.gguf"
$Embed_Model = "$env:USERPROFILE\.cache\huggingface\embed-models\nomic-embed-text-v1.5.Q4_K_M.gguf"
$LogDir = "$env:USERPROFILE\.unsloth\studio\logs"

function Start-Server {
    param([string]$Name, [string]$Model, [int]$Port, [int]$Ctx, [int]$Parallel, [switch]$Embeddings, [string]$ExtraArgs = "")

    Write-Host "Start $Name..." -ForegroundColor Cyan
    $outFile = "$LogDir\${Name}.log"

    $argList = @(
        "-m", "`"$Model`"",
        "--port", $Port,
        "--parallel", $Parallel,
        "-c", $Ctx,
        "-ngl", "99",
        "--alias", "`"$Name`"",
        "--api-key", "`"$API_Key`"",
        "--jinja",
        "--kv-unified"
    )
    if ($Embeddings) {
        $argList += @("--embeddings", "--pooling", "mean")
    }
    if ($ExtraArgs) {
        $argList += $ExtraArgs.Split(' ')
    }
    $argList += "--no-webui"

    $args = $argList -join ' '
    Write-Host "  Args: $args" -ForegroundColor DarkGray

    Start-Process -FilePath "$BasePath\llama-server.exe" `
        -ArgumentList $args `
        -RedirectStandardOutput $outFile `
        -RedirectStandardError "$outFile.err" `
        -WindowStyle Hidden
}

function Test-ServerReady {
    param([int]$Port)
    for ($i = 0; $i -lt 30; $i++) {
        try {
            $r = Invoke-RestMethod -Uri "http://127.0.0.1:$Port/v1/models" -Headers @{"Authorization"="Bearer $API_Key"} -TimeoutSec 2
            return $true
        } catch {
            Start-Sleep -Seconds 2
        }
    }
    return $false
}

switch ($Action) {
    'start' {
        # PostgreSQL check
        $pgService = Get-Service -Name 'postgresql-x64-18' -ErrorAction SilentlyContinue
        if ($pgService.Status -ne 'Running') {
            Write-Host "Starte PostgreSQL..." -ForegroundColor Cyan
            Start-Service -Name 'postgresql-x64-18'
        } else {
            Write-Host "OK PostgreSQL laeuft" -ForegroundColor Green
        }

        # Embedding-Server zuerst (klein, schnell)
        $embedRunning = (Get-Process -Name 'llama-server' -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowTitle -eq '' -or $_.Id -ne $null } | Measure-Object).Count
        $embedPort = Get-NetTCPConnection -LocalPort $Embed_Port -State Listen -ErrorAction SilentlyContinue
        if (-not $embedPort) {
            Start-Server -Name "nomic-embed" -Model $Embed_Model -Port $Embed_Port -Ctx 2048 -Parallel 1 -Embeddings
        } else {
            Write-Host "OK Nomic Embed laeuft auf Port $Embed_Port" -ForegroundColor Green
        }

        Start-Sleep -Seconds 3

        # LLM-Server
        $llmPort = Get-NetTCPConnection -LocalPort $LLM_Port -State Listen -ErrorAction SilentlyContinue
        if (-not $llmPort) {
            Start-Server -Name "qwen-llm" -Model $LLM_Model -Port $LLM_Port -Ctx 16384 -Parallel 4 -ExtraArgs "--no-context-shift --reasoning off --flash-attn on"
        } else {
            Write-Host "OK Qwen LLM laeuft auf Port $LLM_Port" -ForegroundColor Green
        }

        # Warte bis LLM ready
        Write-Host "Warte auf LLM-Ready..." -ForegroundColor Yellow
        if (Test-ServerReady -Port $LLM_Port) {
            Write-Host "OK LLM-Endpoint bereit (Port $LLM_Port)" -ForegroundColor Green
        } else {
            Write-Host "ERR LLM-Endpoint nicht bereit nach 60s" -ForegroundColor Red
        }

        if (Test-ServerReady -Port $Embed_Port) {
            Write-Host "OK Embed-Endpoint bereit (Port $Embed_Port)" -ForegroundColor Green
        } else {
            Write-Host "ERR Embed-Endpoint nicht bereit" -ForegroundColor Red
        }

        

        # Watchdog im Hintergrund starten (Power-basiertes Auto-Stop)
        # WICHTIG (Befund 24.10.2026, 20:14):
        #  - Doppelstart-Guard: mem0-server.ps1 -Action start wird bei jedem
        #    Stack-Start gerufen. Ohne Guard startete jedes Mal eine ZWEITE
        #    Watchdog-Instanz - gemessen waren 6 Instanzen parallel aktiv.
        #    Jede schrieb in dieselbe Log-Datei und blockierte die anderen
        #    ("Der Prozess kann nicht auf die Datei zugreifen"), das Log
        #    blieb dadurch 0 Byte und ohne Diagnose.
        #  - KEIN Redirect auf watchdog.log: der Watchdog schreibt selbst per
        #    Add-Content in genau diese Datei. Ein Redirect darauf sperrt sie
        #    exklusiv. Nutzlast geht deshalb nach watchdog.out.log /
        #    watchdog.err, das eigentliche Log bleibt unberuehrt.
        #  - KEIN -IdleTimeoutSec/-CheckIntervalSec: das Skript kennt nur
        #    CheckIntervalSec und Port. Unbekannte Parameter erzeugten zwar
        #    keinen Fehler, wurden aber still ignoriert.
        $watchdogScript = Join-Path $PSScriptRoot "watchdog-llama-server.ps1"
        if (Test-Path $watchdogScript) {
            $existing = @(Get-CimInstance Win32_Process -Filter "Name='powershell.exe'" -ErrorAction SilentlyContinue |
                Where-Object { $_.CommandLine -match 'watchdog-llama-server\.ps1' })
            if ($existing.Count -gt 0) {
                Write-Host "OK Watchdog laeuft bereits (PID $($existing.ProcessId -join ', ')) - kein Doppelstart" -ForegroundColor Green
            } else {
                Write-Host "Starte Watchdog (Auto-Stop nach 5 Min Idle, NUR wenn Hermes zu)..." -ForegroundColor Cyan
                Start-Process -FilePath "powershell.exe" `
                    -ArgumentList "-ExecutionPolicy Bypass -WindowStyle Hidden -File `"$watchdogScript`" -CheckIntervalSec 5" `
                    -WindowStyle Hidden `
                    -RedirectStandardOutput "$LogDir\watchdog.out.log" `
                    -RedirectStandardError "$LogDir\watchdog.err"
                Write-Host "OK: Watchdog laeuft im Hintergrund" -ForegroundColor Green
            }
        }
# VRAM-Status: EINZIGER belastbarer Beleg, ob das Modell auf der GPU liegt.
        # Offene Ports und ein antwortendes /v1/models beweisen NICHTS - llama.cpp
        # faellt bei fehlenden CUDA-DLLs ohne Fehlermeldung auf die CPU zurueck.
        $vram = [double]((nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits 2>$null) | Out-String).Trim()
        if ($vram -lt 2000) {
            Write-Warning "WARNUNG: VRAM nur $vram MiB - Modell laeuft auf CPU, NICHT auf GPU!"
            Write-Warning "         CUDA-DLLs fehlen im llama-server-Verzeichnis."
            Write-Warning "         Fix: 12 DLLs aus torch\lib nach $BasePath kopieren, dann Stack neu starten."
        } else {
            Write-Host "OK GPU-Auslastung: $([math]::Round($vram/1024,1)) GB - Modell liegt auf GPU" -ForegroundColor Green
        }
    }

    'stop' {
        Write-Host "Stoppe llama-server..." -ForegroundColor Cyan
        Get-Process -Name 'llama-server' -ErrorAction SilentlyContinue | Stop-Process -Force
        Start-Sleep -Seconds 2

        $remaining = Get-Process -Name 'llama-server' -ErrorAction SilentlyContinue
        if ($remaining) {
            Write-Host "ERR Konnte nicht alle Prozesse stoppen" -ForegroundColor Red
        } else {
            Write-Host "OK Alle llama-server gestoppt. GPU + VRAM freigegeben." -ForegroundColor Green
            $vram = (nvidia-smi --query-gpu=memory.used --format=csv,noheader) -replace '[^\d]', ''
            $vramGB = [math]::Round($vram/1024, 1)
            Write-Host "VRAM-Auslastung: $vramGB GB" -ForegroundColor Magenta
        }
    }

    'status' {
        Write-Host "=== Status Mem0-Stack ===" -ForegroundColor Cyan

        # PostgreSQL
        $pg = Get-Service -Name 'postgresql-x64-18' -ErrorAction SilentlyContinue
        if ($pg.Status -eq 'Running') {
            Write-Host "OK PostgreSQL: Running" -ForegroundColor Green
        } else {
            Write-Host "ERR PostgreSQL: $($pg.Status)" -ForegroundColor Red
        }

        # LLM
        $llmPort = Get-NetTCPConnection -LocalPort $LLM_Port -State Listen -ErrorAction SilentlyContinue
        if ($llmPort) {
            $r = Invoke-RestMethod -Uri "http://127.0.0.1:$LLM_Port/v1/models" -Headers @{"Authorization"="Bearer $API_Key"} -ErrorAction SilentlyContinue
            Write-Host "OK Qwen LLM (Port $LLM_Port): $($r.data[0].id)" -ForegroundColor Green
        } else {
            Write-Host "ERR Qwen LLM: nicht erreichbar" -ForegroundColor Red
        }

        # Embed
        $embedPort = Get-NetTCPConnection -LocalPort $Embed_Port -State Listen -ErrorAction SilentlyContinue
        if ($embedPort) {
            $r = Invoke-RestMethod -Uri "http://127.0.0.1:$Embed_Port/v1/models" -Headers @{"Authorization"="Bearer $API_Key"} -ErrorAction SilentlyContinue
            Write-Host "OK Nomic Embed (Port $Embed_Port): $($r.data[0].id)" -ForegroundColor Green
        } else {
            Write-Host "ERR Nomic Embed: nicht erreichbar" -ForegroundColor Red
        }

        # GPU
        $vram = (nvidia-smi --query-gpu=memory.used --format=csv,noheader) -replace '[^\d]', ''
        $util = (nvidia-smi --query-gpu=utilization.gpu --format=csv,noheader) -replace '[^\d]', ''
        $vramGB = [math]::Round($vram/1024, 1)
        Write-Host "GPU: $util% util, $vramGB GB VRAM" -ForegroundColor Magenta
    }

    'restart' {
        & $PSCommandPath -Action 'stop'
        Start-Sleep -Seconds 3
        & $PSCommandPath -Action 'start'
    }
}
