# Mem0 Self-Hosted Setup — Komplettanleitung

> **Status**: ✅ Funktional getestet 2026-10-13
> **LLM auf GPU**: Qwen 3.5 9B Q4_K_M (~5.6 GB VRAM, ~80 tok/s)
> **Embedding auf GPU**: Nomic Embed Text v1.5 (~80 MB)
> **Vector-DB**: PostgreSQL 18.6 + pgvector 0.8.6

---

## 🎯 Was macht dieses Setup?

Lokales KI-Memory für Hermes-VTOL:
- **Fact-Extraction**: Qwen 3.5 9B zerlegt Gespräche in einzelne Fakten
- **Embedding**: Nomic v1.5 (768-dim) vektorisiert Fakten
- **Storage**: PostgreSQL + pgvector für semantische Suche
- **Privacy**: 100% lokal, keine Cloud-Provider

---

## 🏗️ Architektur

```
┌─────────────────────────────────────────────────────────────┐
│ Hermes Desktop (Python)                                       │
│   └─► mem0ai v2.2.1 (Apache 2.0)                            │
│       ├─► LLM-Extraction                                    │
│       │   └─► http://127.0.0.1:50260/v1 (Qwen 3.5 9B)      │
│       └─► Embedding                                          │
│           └─► http://127.0.0.1:50261/v1 (Nomic v1.5)       │
│                                                              │
│   ┌──────────────────────────────────────┐                  │
│   │ PostgreSQL 18.6 + pgvector 0.8.6     │                  │
│   │   DB: mem0  User: postgres           │                  │
│   │   Tabelle: vector_store (768-dim)    │                  │
│   └──────────────────────────────────────┘                  │
└─────────────────────────────────────────────────────────────┘
         │                              │
         ▼                              ▼
┌────────────────────┐         ┌────────────────────┐
│ llama-server #1    │         │ llama-server #2    │
│ Qwen 3.5 9B        │         │ Nomic Embed v1.5   │
│ Q4_K_M, 5.7 GB     │         │ Q4_K_M, 80 MB      │
│ Port 50260         │         │ Port 50261         │
│ ctx=16384          │         │ ctx=2048           │
│ RTX 3060 ~5.6 GB   │         │ RTX 3060 ~80 MB    │
└────────────────────┘         └────────────────────┘
         │                              │
         └──────────────┬───────────────┘
                        ▼
              ┌──────────────────┐
              │ NVIDIA RTX 3060  │
              │ 12 GB VRAM       │
              │ GPU CUDA 13.x    │
              └──────────────────┘
```

---

## 🚀 Quick-Start

### 1. Service-Stack starten

```powershell
# Startet: PostgreSQL, Qwen LLM (GPU), Nomic Embedding (GPU)
powershell -ExecutionPolicy Bypass -File "%USERPROFILE%\Documents\Hermes-VTOL\01_Dokumentation\Mem0-Setup\mem0-server.ps1" -Action start
```

**Erwarteter Output**:
```
Starte PostgreSQL...      # nur falls noch nicht läuft
OK: PostgreSQL laeuft
Start nomic-embed...
OK: Nomic Embed laeuft auf Port 50261
Start qwen-llm...
OK: Qwen LLM laeuft auf Port 50260
OK: LLM-Endpoint bereit (Port 50260)
OK: Embed-Endpoint bereit (Port 50261)
VRAM-Auslastung: 7.1 GB
```

### 2. Status checken

```powershell
powershell -ExecutionPolicy Bypass -File "...\mem0-server.ps1" -Action status
```

### 3. Stack stoppen (GPU freigeben)

```powershell
powershell -ExecutionPolicy Bypass -File "...\mem0-server.ps1" -Action stop
```

---

## 🛠️ Manuelle Komponenten-Starts (falls Skript versagt)

### Qwen LLM (Port 50260)

```bash
"%USERPROFILE%/.unsloth/llama.cpp/build/bin/Release/llama-server.exe" \
  -m "%USERPROFILE%/.cache/huggingface/hub/Qwen3.5-9B-Q4_K_M.gguf" \
  --port 50260 \
  --parallel 4 \
  --flash-attn on \
  --no-context-shift \
  -c 16384 \
  -ngl 99 \
  --alias "unsloth/Qwen3.5-9B-GGUF" \
  --kv-unified \
  --jinja \
  --reasoning off \
  --api-key "<DEIN-LOCALER-LLAMA-API-KEY>"
```

### Nomic Embedding (Port 50261)

```bash
"%USERPROFILE%/.unsloth/llama.cpp/build/bin/Release/llama-server.exe" \
  -m "%USERPROFILE%/.cache/huggingface/embed-models/nomic-embed-text-v1.5.Q4_K_M.gguf" \
  --port 50261 \
  --parallel 1 \
  -c 2048 \
  --alias "nomic-embed-text-v1.5" \
  --api-key "<DEIN-LOCALER-LLAMA-API-KEY>" \
  --embeddings \
  --pooling mean
```

---

## 🐛 DER GPU-FIX: 12 fehlende CUDA-DLLs

**Symptom**: llama-server läuft, antwortet auf `/v1/models`, aber `--list-devices` zeigt `(none)` und alle Inferenz läuft auf CPU (4-6 tok/s statt 80+ tok/s).

**Ursache**: `ggml-cuda.dll` braucht CUDA-Runtime-DLLs, die NICHT im llama-server-Verzeichnis sind.

**Fix** (PowerShell als User, nicht Admin):

```powershell
$SRC = "%USERPROFILE%\.unsloth\studio\unsloth_studio\Lib\site-packages\torch\lib\"
$DST = "%USERPROFILE%\.unsloth\llama.cpp\build\bin\Release\"

Copy-Item "$SRC\cudart64_13.dll"        "$DST\" -Force
Copy-Item "$SRC\cublas64_13.dll"        "$DST\" -Force
Copy-Item "$SRC\cublasLt64_13.dll"      "$DST\" -Force
Copy-Item "$SRC\cudnn64_9.dll"          "$DST\" -Force
Copy-Item "$SRC\cudnn_adv64_9.dll"      "$DST\" -Force
Copy-Item "$SRC\cudnn_cnn64_9.dll"      "$DST\" -Force
Copy-Item "$SRC\cudnn_engines_precompiled64_9.dll" "$DST\" -Force
Copy-Item "$SRC\cudnn_engines_runtime_compiled64_9.dll" "$DST\" -Force
Copy-Item "$SRC\cudnn_graph64_9.dll"    "$DST\" -Force
Copy-Item "$SRC\cudnn_heuristic64_9.dll" "$DST\" -Force
Copy-Item "$SRC\cudnn_ops64_9.dll"      "$DST\" -Force
Copy-Item "$SRC\c10_cuda.dll"           "$DST\" -Force
```

**Verifizierung**:
```powershell
# Test: ggml-cuda.dll lädt jetzt
Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public class T { [DllImport("kernel32.dll")] public static extern IntPtr LoadLibrary(string s); }
'@
[T]::LoadLibrary("%USERPROFILE%\.unsloth\llama.cpp\build\bin\Release\ggml-cuda.dll")
# Wenn der Aufruf nicht fehlschlaegt (= non-zero return) = OK
```

**Danach llama-server neu starten** → sollte `ggml_cuda_init: found 1 CUDA devices` loggen.

---

## 🐍 Mem0 von Python nutzen

```python
import json
from pathlib import Path
from mem0 import Memory

# Config laden
config_path = Path("%USERPROFILE%/Documents/Hermes-VTOL/01_Dokumentation/Mem0-Setup/mem0-config.json")
with open(config_path) as f:
    config = json.load(f)

# Memory-Objekt
m = Memory.from_config(config)

# Fakten hinzufuegen
result = m.add(
    "User arbeitet an Hermes-VTOL, einem zivilen Quadplane mit 16kg MTOM.",
    user_id="willow"
)
print(result)
# Output: {'results': [{'id': '...', 'memory': 'User is working on Hermes-VTOL...', 'event': 'ADD'}]}

# Fakten abfragen
all_facts = m.get_all(filters={"user_id": "willow"})
print(f"Anzahl: {len(all_facts)}")

# Semantische Suche
hits = m.search(
    "Was weisst du ueber mein Drohnen-Projekt?",
    filters={"user_id": "willow"}
)
print(hits)
```

---

## 📋 Konfigurations-Dateien

### `mem0-config.json`

```json
{
  "vector_store": {
    "provider": "pgvector",
    "config": {
      "host": "localhost",
      "port": 5432,
      "user": "postgres",
      "password": "<DEIN-POSTGRES-PASSWORT>",
      "dbname": "mem0",
      "embedding_model_dims": 768
    }
  },
  "llm": {
    "provider": "openai",
    "config": {
      "api_key": "<DEIN-LOCALER-LLAMA-API-KEY>",
      "openai_base_url": "http://127.0.0.1:50260/v1",
      "model": "unsloth/Qwen3.5-9B-GGUF"
    }
  },
  "embedder": {
    "provider": "openai",
    "config": {
      "api_key": "<DEIN-LOCALER-LLAMA-API-KEY>",
      "openai_base_url": "http://127.0.0.1:50261/v1",
      "model": "nomic-embed-text-v1.5",
      "embedding_dims": 768
    }
  }
}
```

---

## 🐛 Troubleshooting

### Problem: "Connection refused" auf Port 50260/50261

**Ursache**: llama-server laeuft nicht.

**Fix**:
```powershell
powershell -ExecutionPolicy Bypass -File "...\mem0-server.ps1" -Action start
```

Oder Status checken:
```powershell
powershell -ExecutionPolicy Bypass -File "...\mem0-server.ps1" -Action status
```

### Problem: LLM antwortet, aber alles auf CPU (4 tok/s statt 80)

**Ursache**: `ggml-cuda.dll` nicht geladen (DLL-Dependencies fehlen).

**Fix**: Siehe [DER GPU-FIX](#-der-gpu-fix-12-fehlende-cuda-dlls)

**Verifizierung**:
- VRAM sollte 5-10 GB belegen (Modell auf GPU)
- `nvidia-smi --query-gpu=memory.used` sollte > 5000 MiB zeigen

### Problem: "request (8228 tokens) exceeds context size (8192)"

**Ursache**: Mem0's Fact-Extraction-Prompt braucht 8228 Tokens, llama-server hat nur 8192 Context.

**Fix**: llama-server mit `-c 16384` starten.

### Problem: HNSW-Index-Fehler (dim > 2000)

**Ursache**: pgvector HNSW-Index unterstuetzt max 2000 Dimensionen. Qwen-Embeddings sind 4096-dim.

**Fix**: Nomic Embed Text v1.5 (768-dim) als Embedder verwenden. Siehe `mem0-config.json`.

### Problem: Mem0 `get_all` / `search` mit `user_id=` schlaegt fehl

**Ursache**: mem0ai v2.x API nutzt `filters={"user_id": ...}` statt `user_id=...`.

**Fix**: Immer `filters={"user_id": "willow"}` verwenden.

### Problem: PowerShell-Skript "ParserError: missing }"

**Ursache**: Datei ist nicht UTF-8, oder PowerShell-BOM-Fehler.

**Fix**: 
- Datei mit Python schreiben (UTF-8 ohne BOM)
- KEINE Sonderzeichen wie `ae`/`oe`/`ue`/`ss` in String-Literals
- KEINE eckigen Klammern `[]` in Write-Host-Strings (Array-Index-Operator!)

---

## 📊 Performance-Vergleich

| Setup | LLM-Loading | Fact-Extraction | Embedding | Gesamt |
|---|---|---|---|---|
| **CPU only (kein CUDA)** | ~5s | 30s+ (CPU-Token-limits) | ~2s | ~40s |
| **GPU mit CUDA (unser Setup)** | ~5s | ~3s | <1s | ~10s |

---

## 🔒 Datenschutz / Privacy

- **Alle Daten lokal** auf `%USERPROFILE%\` (PostgreSQL, Modelle)
- **Keine Cloud-Provider** — kein OpenAI, kein Anthropic
- **API-Key** ist ein lokales Token (nicht von einem Provider)
- **VPS hat keinen Zugriff** auf den Mem0-Stack (Firewall: nur `hermes-agent` Container)

---

## 📁 Datei-Inventar

| Datei | Zweck |
|---|---|
| `mem0-config.json` | Mem0-Config (LLM, Embedder, pgvector) — **lokal, nicht versioniert** |
| `mem0-config.example.json` | dieselbe Config als Vorlage ohne Secrets (versioniert) |
| `mem0-server.ps1` | Start/Stop/Status Helfer |
| `watchdog-llama-server.ps1` | VRAM-Management + einmaliger Startup-Check je Hermes-Start |
| `watchdog-start.vbs` | startet den Watchdog fensterlos und session-unabhaengig |
| `mem0-deps-guard.vbs` | startet den Guard (Pruefung/Reparatur) fensterlos |
| `post-update-fix.ps1` | Prueft + repariert Treiber, Deklaration und DB (`check`/`fix`/`guard`) |
| `mem0_helper.py` | Python-Wrapper fuer add_fact / recall / log_skill |
| `mem0_skill_watcher.py` | loggt neue Skills automatisch in mem0 |
| `03-postgres-check.md` | PostgreSQL + pgvector Setup-Doku |
| `README.md` | Diese Datei |

---

## 🩺 Selbstheilung nach jedem Hermes-Start

Nach **jedem Start von Hermes** prueft der `Mem0-Watchdog` **einmal** (nicht
pollingend) den mem0-Stack und repariert, was fehlt:

| Pruefung | Wenn defekt |
|---|---|
| Postgres-Service `postgresql-x64-18` | Service wird gestartet |
| `psycopg`, `psycopg_pool`, `psycopg2` in der aktiven Plugin-Env | Treiber werden per `uv pip install` nachinstalliert |
| Deklaration des mem0-Plugins (`pyproject.toml`, `plugin.yaml`) | wird wiederhergestellt |
| Verbindung zu `public.mem0` | wird gemeldet |

Ausgeloest wird der Check im Watchdog beim Uebergang "Hermes war aus -> ist
an" (fire-and-forget ueber `mem0-deps-guard.vbs`, ohne Fenster).
Log: `mem0-deps-guard.log`.

**Warum das noetig ist:** `hermes update` baut die Plugin-Env neu und
installiert nur das, was das Plugin **deklariert**. `hermes plugins
install/update mem0` ueberschreibt die Deklaration mit dem Upstream-Stand —
dann fehlen die Treiber und mem0 meldet `Neither 'psycopg' nor 'psycopg2'
library is available`.

Manuell jederzeit pruefen und reparieren:

```powershell
powershell -ExecutionPolicy Bypass -File ".\post-update-fix.ps1" -Action guard
```

---

## 🗓️ History

- **2026-10-13**: Setup komplett, GPU-Fix entdeckt, Mem0 funktional
- **Vorher**: CPU-only, 4 tok/s, Fact-Extraction oft gescheitert

---

## 🧠 Memory-Integration (Hermes-Hooks)

Drei Integration-Punkte fuer Hermes:

### 1. Memory-Hook (automatisch speichern)

Nach jeder User-Message:

```python
from mem0_helper import add_fact
add_fact(user_message, user_id="willow")
```

### 2. Memory-Recall (vor jeder Antwort)

```python
from mem0_helper import recall
context = recall(user_message, user_id="willow", k=3)
system_prompt = f"Du bist Hermes.\n\nRelevantes Memory:\n{context}"
```

### 3. Skill-Memory (nach Skill-Erstellung)

```python
from mem0_helper import log_skill
log_skill("skill-name", "Trigger", "Behavior", category="cat", user_id="willow")
```

### 4. Auto-Skill-Watcher (empfohlen)

```bash
python "%USERPROFILE%\Documents\Hermes-VTOL\01_Dokumentation\Mem0-Setup\mem0_skill_watcher.py"
```

Lueft im Hintergrund, loggt neue Skills automatisch.

### Dateien

- `mem0_helper.py` — Python-Modul (add_fact, recall, log_skill)
- `mem0_skill_watcher.py` — Auto-Logger fuer Skill-Erstellungen
- `mem0-server.ps1` — Start/Stop/Status
- `watchdog-llama-server.ps1` — Power-basiertes Auto-Stop

### Test-Output

```
Logge 2 Skills...
OK: User created a new skill named 'vtol-experte' in the 'aerospace' category
OK: The 'mem0-integration' skill is designed to manage the Mem0 Self-Hosted Stack...

Suche nach Skills:
- User created a new skill named 'vtol-experte' in the 'aerospace' category... (Relevanz: 0.58)
- The 'mem0-integration' skill is designed to manage the Mem0 Self-Hosted Stack... (Relevanz: 0.53)
```
