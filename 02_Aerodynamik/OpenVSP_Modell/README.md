# Doppelrumpf-VTOL — OpenVSP-Modell

OpenVSP-Geometrie des Doppelrumpf-VTOL-Konzepts, erzeugt über den
OpenVSP-MCP-Server (`openvsp-mcp` 0.11.0 → OpenVSP 3.57.1).

| Datei | Inhalt |
| --- | --- |
| `doppelrumpf_vtol.vsp3` | Modellstand (13 Geometrien) |
| `doppelrumpf_vtol_build.vspscript` | Reproduzierbares Erzeugungsskript (AngelScript, MCP `set_commands`) |

## Aufbau

Architektur nach Referenzfoto: zwei parallele Rümpfe, transversales
Hauptflügel über den Rümpfen, Rotoren auf den Rümpfen, V-Leitwerk an den
Rumpfenden, Payload-Gondel mittig vorn.

| Element | Geometrie | Maße / Parameter |
| --- | --- | --- |
| Hauptflügel | `WING` | Halbspanne 0,95 m, Wurzelsehne 0,30 m, Spitzenhinterkante 0,22 m, Sweep 30°, **Wortmann FX 63-137** |
| Rümpfe | 2 × `POD` | Länge 1,45 m, Ø 0,07 m, Y = ±0,31 m, Z = +0,06 m |
| Rotoren | 4 × `PROP` | Ø 0,28 m, 2 Blätter, waagerechte Scheibe (Achse Z) |
| V-Leitwerk | 2 × `WING` | Spannweite 0,30 m, 45° bzw. 135° geneigt, X = 1,28 m |
| Payload-Gondel | `POD` | Länge 0,34 m, Z = −0,07 m |
| Gimbal-Kamera | `POD` | Ø 0,10 m, X = 0,035 m, Z = −0,135 m |
| Antennen | 2 × `POD` | Ø 0,003 m, X = 0,17 m |

## Gemessene Maße (STL-Bounding-Box)

| | Wert |
| --- | --- |
| Länge X | 1,63 m |
| Spannweite Y | 1,90 m |
| Höhe Z | 0,46 m |

## Geometrie-Sets

| Set | Name | Inhalt |
| --- | --- | --- |
| 3 | `Dicke_Ruempfe` | Rümpfe, Payload-Gondel, Gimbal, Antennen |
| 4 | `Duenne_Traegflaechen` | Hauptflügel, V-Leitwerk |

Sets 3/4 sind die Schnittstelle für VSPAERO-Läufe
(`thick_geom_set: 3`, `thin_geom_set: 4`) — siehe
`12_Skripte_Tools/OpenVSP_Batch/README.md`.

## Profil

Das Hauptflügel-Profil stammt aus `../XFLR5_Profile/fx63137.dat`
(Wortmann FX 63-137, Selig-Format, UIUC). Für den OpenVSP-Import nach
`.af` konvertiert: `../XFLR5_Profile/fx63137.af` (49 obere, 49 untere
Punkte).

## Offene Punkte

- **Rümpfe als `POD`:** OpenVSP formt daraus eine Tropfenform — im Render
  laufen die Rümpfe vorn und hinten spitz zu. Geplante Korrektur:
  `FUSELAGE` mit `XS_CIRCLE`-Sektionen (Durchmesser über `SetXSecWidth`,
  Längsposition über `XLocPercent`, Wertebereich 0…1). Ergibt ein echtes
  Rohr mit runden Enden.
- **Kein VSPAERO-Lauf** bisher. Set-Definition und Referenzwerte für
  Sref/Bref/Cref sind vorbereitet, aber noch nicht gerechnet.
- **Keine Massenbilanz.** Die Geometrie ist bewusst grob; Gewicht ist
  laut Projektvorgabe ein Verkaufskriterium und braucht vor der
  Fertigungstauglichkeit eine Schätzung je Baugruppe.

## Reproduktion

```bash
# Skript läuft über den MCP-Server, nicht direkt
C:\OpenVSP\mcp-venv\Scripts\python.exe openvsp_mcp_client.py call \
    openvsp.create_model --args-file request.json
```

`request.json` enthält die `set_commands`-Liste aus
`doppelrumpf_vtol_build.vspscript`.
