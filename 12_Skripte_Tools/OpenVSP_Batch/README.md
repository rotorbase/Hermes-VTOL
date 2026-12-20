# OpenVSP Batch — MCP-Server-Anbindung

Parametrische Flugzeuggeometrie und VSPAERO-Aerodynamik fuer Hermes-VTOL,
angesteuert ueber den `openvsp`-MCP-Server (18 Tools) statt ueber manuelle
GUI-Skripte.

## Installationsstand (Entwickler-PC)

| Komponente | Pfad | Version |
|---|---|---|
| OpenVSP | `C:\OpenVSP\OpenVSP-3.57.1-win64\` | 3.57.1 |
| VSPAERO | `C:\OpenVSP\OpenVSP-3.57.1-win64\vspaero.exe` | 7.2.2 |
| MCP-Server (venv) | `C:\OpenVSP\mcp-venv\` | openvsp-mcp 0.11.0 |
| MCP-SDK | in der venv | mcp 1.30.0 |
| Quellcode | `C:\OpenVSP\openvsp-mcp-src\` | github.com/rhyne1012/openvsp-mcp |

Das Versionspaar 3.57.1 / 7.2.2 ist die vom Upstream-Autor auditierte
Kombination (`tested_version_pair: true`). Die Windows-Binaries selbst sind
nicht Teil der publizierten Validierung — upstream wurden nur macOS arm64 und
Ubuntu 24.04 x86_64 geprueft (`tested_native_build: false`).

Vorhandene Aeltere Version 3.51.3 liegt weiterhin unter
`C:\OpenVSP\OpenVSP-3.51.3-win64\` als Rollback.

## Hermes-Registrierung

Der Server ist in Hermes als MCP-Server `openvsp` registriert und liefert die
Tools mit dem Praefix `mcp__openvsp__`. Konfiguration:

```yaml
mcp_servers:
  openvsp:
    command: "C:\\OpenVSP\\mcp-venv\\Scripts\\python.exe"
    args: ["-m", "openvsp_mcp"]
    env:
      PYTHONPATH: ""            # wichtig: sonst erbt der Prozess die Hermes-venv
      OPENVSP_BIN: "C:/OpenVSP/OpenVSP-3.57.1-win64/vspscript.exe"
      VSPAERO_BIN: "C:/OpenVSP/OpenVSP-3.57.1-win64/vspaero.exe"
```

`PYTHONPATH` muss geleert bleiben. Hermes setzt es global auf die eigene
Install-venv; der MCP-Server laeuft dann mit einer fremden `pydantic_core` und
bricht beim Start mit `ImportError: cannot import name 'ArgsKwargs'` ab.

## Zwei Wege zum Aufruf

### 1. Direkt in Hermes

Tools ohne numerische Parameter funktionieren direkt, z. B. `openvsp.health`,
`openvsp.create_model`, `openvsp.inspect`, `openvsp.preview`,
`openvsp.export_geometry`.

### 2. Ueber `openvsp_mcp_client.py` (mit Zahlen)

Hermes' Argument-Validator repariert Zahlen, die das Modell als Strings
liefert, nur auf Top-Level-Ebene. In verschachtelten Objekten (`analysis.sref`,
`analysis.alpha`, `request.limit`, ...) bleiben sie Strings und die
Pruefung lehnt sie ab. Der MCP-Server selbst ist nicht betroffen.

Deshalb spricht `openvsp_mcp_client.py` denselben Server ueber stdio an und
uebergibt die Argumente unveraendert:

```bash
C:\OpenVSP\mcp-venv\Scripts\python.exe openvsp_mcp_client.py list

C:\OpenVSP\mcp-venv\Scripts\python.exe openvsp_mcp_client.py call \
    openvsp.run_vspaero --args-file request.json
```

`request.json`:

```json
{
  "request": {
    "geometry_file": "%USERPROFILE%/Documents/Hermes-VTOL/02_Aerodynamik/OpenVSP_Modell/drohne.vsp3",
    "case_name": "vtol_cruise",
    "output_dir": "%USERPROFILE%/Documents/Hermes-VTOL/02_Aerodynamik/OpenVSP_Analysen",
    "timeout_seconds": 600,
    "analysis": {
      "thick_geom_set": 3,
      "thin_geom_set": 4,
      "mach": 0.1,
      "alpha": 3.0,
      "beta": 0.0,
      "sref": 12.0,
      "bref": 10.0,
      "cref": 1.2444444444,
      "xcg": 3.0,
      "vinf": 34.03,
      "rho": 1.225,
      "reynolds": 2900000.0,
      "length_unit": "m",
      "ncpu": 4
    }
  }
}
```

## Werkzeug-Details, die man kennen muss

- **Geometrie-Sets sind modellspezifisch.** `thick_geom_set: 3` und
  `thin_geom_set: 4` gelten nur fuer das `simple_aircraft`-Template des
  Servers. Fuer eigene Modelle die Set-IDs mit `openvsp.query`
  (`kind: "sets"`) ermitteln. `-1` deaktiviert einen Oberflaechentyp.
- **Referenzmasse muessen selbst gesetzt werden.** Der Server rechnet nichts
  um. `sref`, `bref`, `cref`, `vinf`, `rho` und `reynolds` sind unabhaengige
  Eingaben; ohne korrekte Werte sind die Koeffizienten bedeutungslos.
  `length_unit` ist nur Dokumentation und konvertiert nichts.
- **`preflight` prueft die Geometrie-Sets, nicht die Physik.** Oberflaechen-
  ueberschneidungen, Netzguete und Eignung der Drohne werden nicht bewertet.
- **Ein Solve dauert rund 40 bis 80 Sekunden** (30 Wake-Iterationen, 4
  Threads). Batch- und Sweep-Tools laufen darueber.
- **Ein Erfolg ist keine Konvergenz.** `numerical_quality.convergence_status`
  steht auf `not_assessed`; die Wake-Historie ist Diagnostik, kein
  Konvergenzkriterium.

## Empfohlener Ablauf fuer VTOL-Analysen

1. Modell in `02_Aerodynamik/OpenVSP_Modell/` pflegen (`.vsp3`).
2. `openvsp.query` mit `kind: "sets"` und `kind: "parameters"` zur
   Bestimmung der Set-IDs und der verstellbaren Parameter.
3. `openvsp.modify` fuer Geometrie-Aenderungen (ersetzt die Quelle erst nach
   Validierung).
4. `openvsp.preflight` vor jedem Solve.
5. `openvsp.sweep` (1-25 Bedingungen sequenziell) oder `openvsp.batch_submit`
   (unabhaengige Faelle parallel, resumierbar) fuer Varianten.
6. `openvsp.read_results` bzw. `openvsp.batch_export` fuer die CSV-/JSON-
   Auswertung.

## Quellen

- Upstream: https://github.com/rhyne1012/openvsp-mcp (MIT, gepflegter Fork von
  Three-Little-Birds/openvsp-mcp)
- OpenVSP-Binaerdateien: https://openvsp.org/download.php
- NASA OpenVSP: https://github.com/nasa/OpenVSP
