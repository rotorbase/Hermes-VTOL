# Doppelrumpf-VTOL — OpenVSP-Modell

OpenVSP-Geometrie des Doppelrumpf-VTOL-Konzepts, erzeugt über den
OpenVSP-MCP-Server (`openvsp-mcp` 0.11.0 → OpenVSP 3.57.1).

| Datei | Inhalt |
| --- | --- |
| `doppelrumpf_vtol.vsp3` | Modellstand (20 Geometrien) |
| `doppelrumpf_vtol_build.vspscript` | Reproduzierbares Erzeugungsskript (AngelScript, MCP `set_commands`) |

## Aufbau

Architektur nach der CAD-Draufsicht (Bauteil-Zeichnung mit
Beschriftung Pitotrohr / Lift Motor / Aileron / Pusher Motor /
Vertical Stabilizer / Elevators):

- **Mittlerer Rumpf** (`Rumpf_Mitte`, `FUSELAGE`): durchgehender Körper von
  der Nase bis zum Heck, läuft **durch das Flügelblatt hindurch**
- **Pusher-Propeller** am hinteren Ende dieses Rumpfes, Achse X → Vorschub
- **Hauptflügel** quer, mittig, geht durch den mittleren Rumpf
- **Zwei Rümpfe** parallel, jeweils vorn und hinten ein Lift-Rotor
- **V-Leitwerke** an den Rumpfenden, 13,67° zur Senkrechten **nach innen** geneigt;
  ihre Spitzen treffen die Enden des Höhenruders
- **Höhenruder** als **Π-Bügel** quer über beiden Leitwerksspitzen, an beiden
  Enden mit den Flossenspitzen verbunden (kein Überstand)
- **Pitotrohr** an der Rumpfnase, **Gimbal-Kamera** unter dem Rumpf

### Antriebskonzept

| | Anzahl | Achse | Aufgabe |
| --- | --- | --- | --- |
| Lift-Rotoren | 4 | Z (waagerechte Scheibe) | Schwebeflug, je 2 pro Rumpf |
| Pusher | 1 | X (längs) | Vorschub, am Ende des mittleren Rumpfes |

### Geometrien

| Element | Geometrie | Maße / Parameter |
| --- | --- | --- |
| Hauptflügel | `WING` | Halbspanne 0,95 m, Wurzelsehne 0,174 m, Spitzenhinterkante 0,137 m, Sweep 2°, **Wortmann FX 63-137** |
| Rümpfe | 2 × `FUSELAGE` | Länge 0,97 m, Ø 0,050 m, Kreis-Sektionen (`XS_CIRCLE`), Y = ±0,28 m, Z = +0,055 m |
| Mittlerer Rumpf | `FUSELAGE` | Länge 0,50 m, Ø max 0,114 m, X = 0…0,50 m, Z = +0,035 m |
| V-Leitwerke | 2 × `WING` | Halbspanne 0,1647 m, Wurzelsehne 0,227 m, Spitzenhinterkante 0,140 m, Sweep 30°, 76,33° bzw. 103,67° geneigt (13,67° zur Senkrechten, **nach innen**), X = 0,814 m, Y = ∓0,28 m, Z = +0,055 m — Spitzen treffen die Enden des Höhenruders |
| Höhenruder | `WING` | Spannweite 0,482 m, Sehne 0,135 m, Z = +0,215 m — Π-Bügel, beide Enden mit den Flossenspitzen verbunden (kein Überstand) |
| Lift-Rotoren | 4 × `PROP` | Ø 0,21 m (vorn) / 0,17 m (hinten), 3 Blätter, `Y_Rel_Rotation` −90 (Achse Z) |
| Pusher | `PROP` | Ø 0,20 m, 3 Blätter, keine Rotation (Achse X) |
| Motorpods | 5 × `POD` | 4 Lift-Pods + 1 Schub-Pod |
| Pitotrohr | `POD` | Ø 0,006 m, X = −0,01 m, Y = −0,05 m, Z = +0,055 m |
| Gimbal-Kamera | `POD` | Ø 0,079 m, X = 0,30 m, Z = −0,05 m |

## Gemessene Maße (STL-Bounding-Box)

| | Wert |
| --- | --- |
| Länge X | 1,13 m |
| Spannweite Y | 1,90 m |
| Höhe Z | 0,28 m |

## Geometrie-Sets

| Set | Name | Inhalt |
| --- | --- | --- |
| 3 | `Dicke_Ruempfe` | Rümpfe, mittlerer Rumpf, Gimbal, Motorpods, Pitotrohr |
| 4 | `Duenne_Traegflaechen` | Hauptflügel, V-Leitwerke, Höhenruder |

Sets 3/4 sind die Schnittstelle für VSPAERO-Läufe
(`thick_geom_set: 3`, `thin_geom_set: 4`) — siehe
`12_Skripte_Tools/OpenVSP_Batch/README.md`.

## Profil

Das Hauptflügel-Profil stammt aus `../XFLR5_Profile/fx63137.dat`
(Wortmann FX 63-137, Selig-Format, UIUC). Für den OpenVSP-Import nach
`.af` konvertiert: `../XFLR5_Profile/fx63137.af` (49 obere, 49 untere
Punkte).

## Abgleich mit der CAD-Vorlage

Die Positionen wurden pixelgenau aus der CAD-Draufsicht ausgemessen und
mit 1092 px/m umgerechnet (Bezugsgröße 1,90 m Spannweite):

| Landmarke | CAD | Modell |
| --- | --- | --- |
| Rumpfnase | y = 221 px | X = 0,000 m |
| Rumpfende / Pusher | y = 766 px | X = 0,498 m |
| Flügel-Vorderkante | y = 576 px | X = 0,325 m |
| Flügel-Hinterkante | y = 774 px | X = 0,500 m |
| Lift-Motor vorn | y = 305 px | X = 0,077 m |
| Lift-Motor hinten | y = 925 px | X = 0,644 m |
| Boom-Rohrmitte | x = 842 / 1437 px | Y = ∓0,28 m |

## Offene Punkte

- **Keine Ruderflächen.** Die CAD-Beschriftung nennt Aileron und
  Elevators. In OpenVSP sind die hinteren Flächen per `TE_Flap_Flag`
  aktivierbar, das Setzen über `SetParmVal`/`SetParmValUpdate` auf den
  Container `XSec_1` bleibt jedoch wirkungslos (Flag bleibt 0, keine
  Fehlermeldung) — der Wert wird offenbar nur interaktiv gesetzt.
  Alternative: Aileron/Elevator als eigene `WING`-Geometrien anlegen.
- **Kein VSPAERO-Lauf** bisher. Set-Definition und Referenzwerte für
  Sref/Bref/Cref sind vorbereitet, aber noch nicht gerechnet.
- **Keine Massenbilanz.** Die Geometrie ist bewusst grob; Gewicht ist
  laut Projektvorgabe ein Verkaufskriterium und braucht vor der
  Fertigungstauglichkeit eine Schätzung je Baugruppe.
- **Rotorblätter ohne Twist/Steigung modelliert.**

## Reproduktion

```bash
# Skript läuft über den MCP-Server, nicht direkt
C:\OpenVSP\mcp-venv\Scripts\python.exe openvsp_mcp_client.py call \
    openvsp.create_model --args-file request.json
```

`request.json` enthält die `set_commands`-Liste aus
`doppelrumpf_vtol_build.vspscript`.
