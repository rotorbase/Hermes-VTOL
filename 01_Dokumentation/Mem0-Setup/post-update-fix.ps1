<#
    post-update-fix.ps1 - repariert den mem0-Plugin-Python-Env nach einem
    Hermes-Update bzw. nach einem Plugin-Reinstall.

    WARUM DAS NOETIG IST (gemessen 30.12.2026)
    Das mem0-Plugin laeuft im Host-Prozess (plugins.isolation: host); der Import
    von psycopg/psycopg2 kommt aus der Plugin-Env, die per PYTHONPATH injiziert
    wird. Beim Rebuild der Plugin-Env (neue Env-UUID) installiert Hermes nur das,
    was das Plugin DEKLARIERT. Upstream (mem0ai/mem0 @ 43849c6e) deklariert in
    [project].dependencies nur mem0ai + httpx; psycopg2-binary steht nur als
    optionales Extra (wird ohne Anforderung nicht installiert). Ergebnis: neue
    Env ohne Treiber -> "Neither 'psycopg' nor 'psycopg2' library is available".
    Ein `hermes plugins install/update mem0` ueberschreibt die Deklaration
    zusaetzlich mit dem Upstream-Stand.

    WAS DIESES SKRIPT TUT
      1. Aktive Plugin-Environment ermitteln (pm.environments.selected_venv, mit Fallback)
      2. Backup: mem0.json + Paketliste der aktiven Env
      3. psycopg[binary,pool] + psycopg2-binary in die aktive Env installieren (uv pip)
      4. Verifizieren: Import psycopg/psycopg_pool/psycopg2/mem0 (MIT geleertem
         PYTHONPATH, sonst blendet die alte Env den Fehler weg) + DB + Zeilenzahl
      5. Optional (-RestartGateway): Gateway neu starten

    ACTIONS
      check  - nur Diagnose, keine Aenderung
      fix    - Diagnose + Nachinstallation der Treiber in die aktive Env
      guard  - unattended: Deklaration (pyproject.toml/plugin.yaml) pruefen und
               wiederherstellen, aktive Env auf die 4 Pakete pruefen, fehlende
               nachinstallieren. Vom Task "Mem0-Deps-Guard" aufgerufen.

    AUFRUFE
      powershell.exe -ExecutionPolicy Bypass -File "%USERPROFILE%\Documents\Hermes-VTOL\01_Dokumentation\Mem0-Setup\post-update-fix.ps1"
      powershell.exe -ExecutionPolicy Bypass -File "...\post-update-fix.ps1" -Action check
      powershell.exe -ExecutionPolicy Bypass -File "...\post-update-fix.ps1" -Action guard
#>

param(
    [Parameter()]
    [ValidateSet('fix', 'check', 'guard')]
    [string]$Action = 'fix',

    [switch]$RestartGateway,

    # Optional: feste Environment statt der von pm ermittelten (fuer Tests)
    [string]$EnvPath = ''
)

$ErrorActionPreference = 'Stop'

$SetupDir      = if ($PSScriptRoot) { $PSScriptRoot } else { Join-Path (Get-Location) '01_Dokumentation\Mem0-Setup' }
$HermesRoot    = Join-Path $env:LOCALAPPDATA 'hermes\hermes-agent'
$ProfileDir    = Join-Path $env:LOCALAPPDATA 'hermes\profiles\testbot'
$Mem0Config    = Join-Path $ProfileDir 'mem0.json'
$InstallsRoot  = Join-Path $env:LOCALAPPDATA 'hermes\installs'
$Stamp         = Get-Date -Format 'yyyyMMdd-HHmmss'
$LogFile       = Join-Path $SetupDir "post-update-fix-$Stamp.log"
$GuardLog      = Join-Path $SetupDir 'mem0-deps-guard.log'
$WorkDir       = $env:TEMP
$PluginDir     = Join-Path $ProfileDir 'plugins\mem0'

$PsycopgSpec  = 'psycopg[binary,pool]>=3.3,<4'
$Psycopg2Spec = 'psycopg2-binary>=2.9,<3'

$Utf8NoBom = New-Object System.Text.UTF8Encoding($false)

if ($Action -eq 'guard') {
    # Guard laeuft unbeaufsichtigt: ein einziges, rotierendes Log statt
    # einer Datei pro Lauf (alle 5 min = 288 Dateien/Tag).
    $LogFile = $GuardLog
    if ((Test-Path $LogFile) -and ((Get-Item $LogFile).Length -gt 262144)) {
        Move-Item -Path $LogFile -Destination "$GuardLog.1" -Force
    }
}

function Write-Log {
    param([string]$Message, [string]$Level = 'INFO')
    $line = '[{0}] {1,-5} {2}' -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $Level, $Message
    Write-Host $line
    [System.IO.File]::AppendAllText($LogFile, $line + [Environment]::NewLine, $Utf8NoBom)
}

function New-TempScript {
    param([string]$Name, [string]$Code)
    $path = Join-Path $WorkDir $Name
    [System.IO.File]::WriteAllText($path, $Code, $Utf8NoBom)
    return $path
}

function Invoke-PythonFile {
    param([string]$Python, [string]$ScriptPath, [string]$Label)
    $prev = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    # WICHTIG (30.12.2026): PYTHONPATH leeren. Die Hermes-Session erbt die
    # site-packages der ERSTEN aktiven Plugin-Env. Ohne das leert der Import-Test
    # die alte Env und meldet "IMPORTS OK" fuer eine Env, in der psycopg fehlt.
    $prevPythonPath = $env:PYTHONPATH
    $env:PYTHONPATH = ''
    Push-Location $WorkDir
    try {
        $output = & $Python $ScriptPath 2>&1
        $rc = $LASTEXITCODE
    } finally {
        Pop-Location
        $ErrorActionPreference = $prev
        if ($null -eq $prevPythonPath) { Remove-Item Env:PYTHONPATH -ErrorAction SilentlyContinue }
        else { $env:PYTHONPATH = $prevPythonPath }
    }
    foreach ($line in $output) { Write-Log ("  {0}" -f $line) }
    if ($rc -ne 0) { Write-Log "$Label fehlgeschlagen (Exitcode $rc)" 'ERROR' }
    return $rc
}

function Invoke-Native {
    param([string]$Exe, [string[]]$NativeArgs, [string]$Label)
    $prev = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    Push-Location $WorkDir
    try {
        $output = & $Exe @NativeArgs 2>&1
        $rc = $LASTEXITCODE
    } finally {
        Pop-Location
        $ErrorActionPreference = $prev
    }
    foreach ($line in $output) { Write-Log ("  {0}" -f $line) }
    if ($rc -ne 0) { Write-Log "$Label fehlgeschlagen (Exitcode $rc)" 'ERROR' }
    return $rc
}

function Get-ActivePluginEnv {
    $python = Join-Path $HermesRoot 'venv\Scripts\python.exe'
    if (Test-Path $python) {
        $env:HERMES_ROOT = $HermesRoot
        $code = @'
import os, pathlib, sys
root = pathlib.Path(os.environ['HERMES_ROOT']).resolve()
sys.path.insert(0, str(root))
from pm.environments import selected_venv
print(selected_venv(root))
'@
        $pyFile = New-TempScript -Name 'hermes_pm_selected_venv.py' -Code $code
        $prev = $ErrorActionPreference
        $ErrorActionPreference = 'Continue'
        Push-Location $HermesRoot
        try {
            $out = & $python $pyFile 2>&1
            $rc = $LASTEXITCODE
        } finally {
            Pop-Location
            $ErrorActionPreference = $prev
        }
        if ($rc -eq 0) {
            $resolved = ($out | Select-Object -Last 1).ToString().Trim()
            if ($resolved -and (Test-Path $resolved)) { return $resolved }
            Write-Log "selected_venv() lieferte '$resolved' - Fallback per Dateisystem" 'WARN'
        } else {
            Write-Log 'pm.environments.selected_venv() nicht aufrufbar - Fallback per Dateisystem' 'WARN'
        }
    }

    # Fallback: juengste venv unter installs/*/environments/*/venv
    $candidate = Get-ChildItem -Path $InstallsRoot -Directory -ErrorAction SilentlyContinue |
        ForEach-Object { Get-ChildItem -Path (Join-Path $_.FullName 'environments') -Directory -ErrorAction SilentlyContinue } |
        ForEach-Object { $v = Join-Path $_.FullName 'venv'; if (Test-Path $v) { Get-Item $v } } |
        Sort-Object LastWriteTime -Descending |
        Select-Object -First 1
    if (-not $candidate) { throw 'Keine Plugin-Environment unter hermes\installs gefunden.' }
    return $candidate.FullName
}

function Test-PackageSet {
    param([string]$EnvPath)
    $py = Join-Path $EnvPath 'Scripts\python.exe'
    if (-not (Test-Path $py)) { return $false }
    $env:MEM0_ENV_PATH = $EnvPath
    $code = @'
import importlib, os
target = os.environ.get('MEM0_ENV_PATH', '').lower().replace('\\', '/')
bad = False
for m in ('psycopg', 'psycopg_pool', 'psycopg2', 'mem0'):
    try:
        mod = importlib.import_module(m)
    except Exception as exc:
        print('FEHLT', m, type(exc).__name__, exc)
        bad = True
        continue
    origin = (getattr(mod, '__file__', '') or '').replace('\\', '/').lower()
    where = 'ZIEL-ENV' if origin.startswith(target) else 'FREMDE ENV'
    if where != 'ZIEL-ENV':
        bad = True
    print('OK', m, '<-', origin, where)
if bad:
    raise SystemExit(1)
print('IMPORTS OK')
'@
    $pyFile = New-TempScript -Name 'hermes_mem0_check_imports.py' -Code $code
    return ((Invoke-PythonFile -Python $py -ScriptPath $pyFile -Label 'Import-Check') -eq 0)
}

function Test-Database {
    param([string]$EnvPath)
    if (-not (Test-Path $Mem0Config)) {
        Write-Log "mem0.json fehlt: $Mem0Config" 'ERROR'
        return $false
    }
    $env:MEM0_JSON = $Mem0Config
    $py = Join-Path $EnvPath 'Scripts\python.exe'
    $code = @'
import json, os
import psycopg
cfg = json.load(open(os.environ['MEM0_JSON'], encoding='utf-8'))['oss']['vector_store']['config']
with psycopg.connect(host=cfg['host'], port=cfg['port'], user=cfg['user'],
                      password=cfg['password'], dbname=cfg['dbname'], connect_timeout=8) as conn:
    with conn.cursor() as cur:
        cur.execute('SELECT count(*) FROM public.mem0')
        print('mem0 rows:', cur.fetchone()[0])
'@
    $pyFile = New-TempScript -Name 'hermes_mem0_check_db.py' -Code $code
    return ((Invoke-PythonFile -Python $py -ScriptPath $pyFile -Label 'DB-Check') -eq 0)
}

function Ensure-PostgresService {
    # Datenbank-Check: laeuft der Postgres-Service? Wenn nicht, wird er gestartet.
    $svc = Get-Service -Name 'postgresql-x64-18' -ErrorAction SilentlyContinue
    if (-not $svc) {
        Write-Log 'Postgres-Service postgresql-x64-18 nicht gefunden - DB-Check nicht moeglich.' 'WARN'
        return $false
    }
    if ($svc.Status -eq 'Running') {
        Write-Log 'Postgres-Service laeuft.' 'OK'
        return $true
    }
    Write-Log 'Postgres laeuft nicht - starte Service ...' 'WARN'
    try {
        Start-Service -Name 'postgresql-x64-18' -ErrorAction Stop
    } catch {
        Write-Log "Postgres-Start fehlgeschlagen: $($_.Exception.Message)" 'ERROR'
        return $false
    }
    for ($i = 0; $i -lt 15; $i++) {
        Start-Sleep -Seconds 1
        if ((Get-Service -Name 'postgresql-x64-18' -ErrorAction SilentlyContinue).Status -eq 'Running') {
            Write-Log 'Postgres gestartet und laeuft.' 'OK'
            return $true
        }
    }
    Write-Log 'Postgres-Start nicht verifiziert.' 'ERROR'
    return $false
}

function Ensure-PluginDeclaration {
    # Sicherstellt, dass das mem0-Plugin die Postgres-Treiber DEKLARIERT.
    # Ohne Deklaration installiert der naechste Env-Rebuild die Treiber nicht.
    $py = Join-Path $PluginDir 'pyproject.toml'
    $ya = Join-Path $PluginDir 'plugin.yaml'
    if (-not (Test-Path $py)) { Write-Log "Plugin-Manifest fehlt: $py" 'ERROR'; return $false }
    $changed = $false

    # --- pyproject.toml: [project].dependencies neu setzen ---
    $text = [System.IO.File]::ReadAllText($py)
    if ($text -notmatch [regex]::Escape('psycopg[binary,pool]')) {
        $nl = if ($text.Contains("`r`n")) { "`r`n" } else { "`n" }
        $lines = $text -split "`r`n|`n"
        $out = New-Object System.Collections.Generic.List[string]
        $inBlock = $false
        $done = $false
        foreach ($line in $lines) {
            if ((-not $done) -and ($line -match '^\s*dependencies\s*=\s*\[\s*$')) {
                $out.Add('dependencies = [')
                $out.Add('    "mem0ai>=2.0.10,<3",')
                $out.Add('    "httpx>=0.27,<1",')
                $out.Add('    "psycopg[binary,pool]>=3.3,<4",')
                $out.Add('    "psycopg2-binary>=2.9,<3",')
                $out.Add(']')
                $inBlock = $true
                $done = $true
                continue
            }
            if ($inBlock) {
                if ($line -match '^\s*\]') { $inBlock = $false }
                continue
            }
            $out.Add($line)
        }
        if ($done) {
            [System.IO.File]::WriteAllText($py, ($out -join $nl), $Utf8NoBom)
            $changed = $true
        } else {
            Write-Log 'pyproject.toml: dependencies-Block nicht gefunden - Deklaration unveraendert.' 'WARN'
        }
    }

    # --- plugin.yaml: pip_dependencies neu setzen ---
    if (Test-Path $ya) {
        $y = [System.IO.File]::ReadAllText($ya)
        if ($y -notmatch [regex]::Escape('psycopg[binary,pool]')) {
            $nl = if ($y.Contains("`r`n")) { "`r`n" } else { "`n" }
            $lines = $y -split "`r`n|`n"
            $out = New-Object System.Collections.Generic.List[string]
            $inBlock = $false
            $done = $false
            foreach ($line in $lines) {
                if ((-not $done) -and ($line -match '^\s*pip_dependencies\s*:\s*$')) {
                    $out.Add('pip_dependencies:')
                    $out.Add('  - mem0ai>=2.0.10,<3')
                    $out.Add('  - httpx>=0.27,<1')
                    $out.Add('  - psycopg[binary,pool]>=3.3,<4')
                    $out.Add('  - psycopg2-binary>=2.9,<3')
                    $inBlock = $true
                    $done = $true
                    continue
                }
                if ($inBlock) {
                    if ($line -match '^\s*-\s') { continue }
                    $inBlock = $false
                }
                $out.Add($line)
            }
            if ($done) {
                [System.IO.File]::WriteAllText($ya, ($out -join $nl), $Utf8NoBom)
                $changed = $true
            } else {
                Write-Log 'plugin.yaml: pip_dependencies-Block nicht gefunden - Deklaration unveraendert.' 'WARN'
            }
        }
    }

    # --- Kontrolle ---
    $check = [System.IO.File]::ReadAllText($py)
    $ok = ($check -match [regex]::Escape('psycopg[binary,pool]')) -and ($check -match [regex]::Escape('psycopg2-binary'))
    if (-not $ok) { Write-Log 'Plugin-Deklaration enthaelt die Postgres-Treiber NICHT.' 'ERROR'; return $false }
    if ($changed) { Write-Log 'Plugin-Deklaration wiederhergestellt (psycopg + psycopg2).' 'OK' }
    else          { Write-Log 'Plugin-Deklaration enthaelt psycopg + psycopg2.' 'OK' }
    return $true
}

# ---------------------------------------------------------------- Hauptlauf ----
Write-Log "post-update-fix gestartet (Action=$Action)" 'INFO'
Write-Log "Logdatei: $LogFile" 'INFO'

Write-Log 'Aktive Plugin-Environment ermitteln ...' 'INFO'
if ($EnvPath) {
    $ActiveEnv = $EnvPath
    Write-Log "EnvPath gesetzt: $ActiveEnv" 'INFO'
} else {
    $ActiveEnv = Get-ActivePluginEnv
}
$EnvPython  = Join-Path $ActiveEnv 'Scripts\python.exe'
Write-Log "Aktive Env: $ActiveEnv" 'INFO'

$pyVersion = & $EnvPython --version 2>&1
Write-Log "Env-Python: $pyVersion" 'INFO'

$importsOk = Test-PackageSet -EnvPath $ActiveEnv
if ($importsOk) {
    Write-Log 'psycopg/psycopg_pool/psycopg2/mem0 importierbar (Ziel-Env).' 'OK'
} else {
    Write-Log 'Imports unvollstaendig oder aus fremder Env.' 'ERROR'
}

if ($Action -eq 'guard') {
    if (-not (Ensure-PluginDeclaration)) { Write-Log 'Guard: Deklaration nicht reparierbar.' 'ERROR'; exit 1 }
    Ensure-PostgresService
    if ($importsOk) {
        $guardDbOk = Test-Database -EnvPath $ActiveEnv
        if ($guardDbOk) {
            Write-Log 'Guard: Datenbank laeuft, Treiber + Deklaration vollstaendig.' 'OK'
        } else {
            Write-Log 'Guard: Treiber + Deklaration ok, aber Postgres nicht erreichbar.' 'ERROR'
            exit 1
        }
        exit 0
    }
    Write-Log 'Guard: Treiber fehlen - Reparaturlauf startet.' 'WARN'
}

$dbOk = $false
if ($importsOk) {
    $dbOk = Test-Database -EnvPath $ActiveEnv
    if ($dbOk) { Write-Log 'Postgres erreichbar, public.mem0 lesbar.' 'OK' }
    else      { Write-Log 'Postgres-Verbindung fehlgeschlagen.' 'ERROR' }
} else {
    Write-Log 'DB-Check uebersprungen (Treiber fehlen).' 'WARN'
}

if ($Action -eq 'check') {
    Write-Log 'Action=check: keine Aenderungen vorgenommen.' 'INFO'
    if ($importsOk -and $dbOk) { Write-Log 'ERGEBNIS: mem0-Stack gesund.' 'OK'; exit 0 }
    Write-Log 'ERGEBNIS: mem0-Stack reparieren (-Action fix).' 'WARN'
    exit 1
}

if (-not $importsOk) {
    Write-Log 'Backup der Konfiguration ...' 'INFO'
    $backup = "$Mem0Config.bak-post-update-$Stamp"
    Copy-Item -Path $Mem0Config -Destination $backup -Force
    Write-Log "Backup: $backup" 'INFO'

    $sitePackages = Join-Path $ActiveEnv 'Lib\site-packages'
    $pkgList = Join-Path $SetupDir "packages-before-post-update-$Stamp.txt"
    if (Test-Path $sitePackages) {
        Get-ChildItem -Path $sitePackages -Directory | Select-Object -ExpandProperty Name |
            Sort-Object | Out-File -FilePath $pkgList -Encoding utf8
        Write-Log "Paketliste vorher: $pkgList" 'INFO'
    }

    Write-Log "Installiere $PsycopgSpec und $Psycopg2Spec in die aktive Env ..." 'INFO'
    $uvExe = $null
    $uvManaged = Get-ChildItem -Path (Join-Path $env:LOCALAPPDATA 'hermes\tools') -Directory -Filter 'uv-*' -ErrorAction SilentlyContinue |
        ForEach-Object { Join-Path $_.FullName 'uv.exe' } | Where-Object { Test-Path $_ } | Select-Object -First 1
    if ($uvManaged) { $uvExe = $uvManaged }
    else {
        $uvCmd = Get-Command uv -ErrorAction SilentlyContinue
        if ($uvCmd) { $uvExe = $uvCmd.Source }
    }
    if ($uvExe) {
        $rc = Invoke-Native -Exe $uvExe -NativeArgs @('pip', 'install', '--python', $EnvPython, $PsycopgSpec, $Psycopg2Spec) -Label 'uv pip install'
    } else {
        Write-Log 'uv nicht gefunden - Fallback auf pip im Env-Python' 'WARN'
        $rc = Invoke-Native -Exe $EnvPython -NativeArgs @('-m', 'pip', 'install', $PsycopgSpec, $Psycopg2Spec) -Label 'pip install'
    }
    if ($rc -ne 0) { Write-Log 'Installation fehlgeschlagen - Abbruch.' 'ERROR'; exit 1 }

    $importsOk = Test-PackageSet -EnvPath $ActiveEnv
    if (-not $importsOk) {
        Write-Log 'Imports nach Installation weiterhin fehlerhaft.' 'ERROR'
        Write-Log 'Fehlt nur mem0 (mem0ai)? Dann ist die Plugin-Env unvollstaendig -> hermes plugins install mem0 --yes-deps --enable' 'WARN'
        exit 1
    }
    Write-Log 'psycopg/psycopg_pool/psycopg2/mem0 jetzt importierbar (Ziel-Env).' 'OK'

    $dbOk = Test-Database -EnvPath $ActiveEnv
    if ($dbOk) { Write-Log 'Postgres erreichbar, public.mem0 lesbar.' 'OK' }
    else      { Write-Log 'Postgres-Verbindung fehlgeschlagen.' 'ERROR'; exit 1 }
}

if ($RestartGateway) {
    Write-Log 'Gateway neu starten ...' 'INFO'
    $hermesCmd = Get-Command hermes -ErrorAction SilentlyContinue
    if ($hermesCmd) {
        $rc = Invoke-Native -Exe $hermesCmd.Source -NativeArgs @('gateway', 'restart') -Label 'hermes gateway restart'
        if ($rc -eq 0) { Write-Log 'Gateway neu gestartet.' 'OK' }
    } else {
        Write-Log 'hermes CLI nicht im PATH - Gateway bitte manuell neu starten.' 'WARN'
    }
}

if ($Action -eq 'guard') {
    Write-Log 'ERGEBNIS: Guard durch - Deklaration und Treiber in Ordnung.' 'OK'
    Write-Log "Log: $LogFile" 'INFO'
    exit 0
}

Write-Log 'ERGEBNIS: mem0-Stack gesund (Treiber + DB geprueft).' 'OK'
Write-Log 'Naechster Schritt: neue Session starten, dann mem0_search - der Plugin-Host der laufenden Session hat psycopg beim Start gecacht.' 'INFO'
Write-Log "Log: $LogFile" 'INFO'
exit 0
