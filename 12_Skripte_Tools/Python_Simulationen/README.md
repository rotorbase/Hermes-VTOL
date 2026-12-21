# Python-Simulationen — Doppelrumpf-Quadplane

Offener Python-Stack zur Simulation des Hermes-VTOL-Doppelrumpf-Quadplans.

| Datei | Zweck |
| --- | --- |
| `viewer_doppelrumpf.html` | **Interaktiver 3D-Viewer** — eigenständig, keine Installation nötig. Doppelklick genügt. |
| `analyse_vtol.py` | Hauptauswertung: erzeugt `02_Aerodynamik/OpenVSP_Analysen/Auswertung.md` |
| `vtol_core.py` | Flugphysik-Kern: BEMT-Rotor, VSPAERO-Polar-DB, 6-DOF-Integrator |
| `export_polars.py` | Liest VSPAERO-`.polar`-Dateien und gibt sie als Tabelle/JSON aus |
| `geoms/` | 18 einzeln exportierte OBJ-Dateien aus dem OpenVSP-Modell (für die Geometriemessung) |
| `viewer.html` + `three.min.js` + `mesh.json.js` + `aero.js` | Quellvarianten des Viewers (für Änderungen, nicht zum Ausführen) |

## Viewer starten

```bat
start viewer_doppelrumpf.html
```

Die Datei enthält three.js, die Meshdaten und die VSPAERO-Polaren inline — sie
läuft offline direkt aus dem Dateisystem.

**Steuerung:** W/S Schub · A/D Roll · Q/E Nick · Pfeiltasten Gier ·
Maus ziehen = Kamera drehen · Rad = zoomen · Leertaste = Pause

**Flugmodi:** Automatik (Schweben → Transition → Cruise) · Schweben ·
Segelflug · freie Steuerung

## Auswertung neu erzeugen

```bash
python analyse_vtol.py \
  --analysen 02_Aerodynamik/OpenVSP_Analysen \
  --geoms 12_Skripte_Tools/Python_Simulationen/geoms \
  --out 02_Aerodynamik/OpenVSP_Analysen/Auswertung.md
```

Benötigt nur die Standardbibliothek.

## Modellgrundlagen

**Geometrie** — OpenVSP 3.57.1, `doppelrumpf_vtol.vsp3`. Die 18 Bauteile
wurden einzeln als OBJ exportiert; daraus stammen Bounding-Boxen und
benetzte Flächen. Referenzwerte: Flügelfläche 0,29545 m² (OpenVSP
`CurvedArea`), Spannweite 1,90 m, mittlere Sehne 0,15623 m.

**Aerodynamik** — VSPAERO 7.2.2, vier Sweeps in
`02_Aerodynamik/OpenVSP_Analysen/`:

| Sweep | Zweck |
| --- | --- |
| `alpha_v25` | α = 0…12° bei 25 m/s, Vollmodell (Set 3 dick + Set 4 dünn) |
| `wing_only` | nur Hauptflügel — Trennung Flügel/Rest |
| `tail_only` | nur V-Leitwerke + Höhenruder |
| `beta_v25` | β = −6…+6° bei α = 4° — Seitenwindverhalten |

Referenzwerte (`sref` 0,29545 m², `bref` 1,90 m, `cref` 0,15623 m,
`xcg` 0,400 m, V∞ 25 m/s, Re = 267 449) sind modellspezifisch gesetzt.

**Rotoren** — Blade-Element-Momentum-Theory, 8 Elemente je Blatt, Impuls-
gleichung iterativ gelöst. Der Blattwinkelverlauf wird aus dem Auslegungspunkt
konstruiert. Profilverluste: c_d0 = 0,010, Osward 0,85, AR aus der
Blattgeometrie.

Das Modell ist gegen zwei Herstellerdatenpunkte validiert (Schub ±3 %,
elektrische Leistung ±7 %) — siehe Abschnitt 2 der Auswertung.

**Flugmodell** — starrer Körper, 6 DOF, Quaternion-Lage, Rotortragflächen
(Set 3) und Trägflächen (Set 4) getrennt, Höhenruder und V-Leitwerke als
zusätzliche Momente.

## Grenzen des Modells

- **VSPAERO ist VLM ohne Stall.** Die CL-Polare enden bei α = 12°. Für
  Trimmpunkte unter 25 m/s ist der nötige Anstellwinkel größer als der
  gemessene Bereich — die Aussage lautet dann „nicht fliegbar in dieser
  Konfiguration", nicht „stallt bei α = x".
- **Rotorsättigung.** Bei 9996 rpm liefern die Rotoren 78,4 N. Der Schub ist
  damit an der Motorgrenze gesättigt; eine Steuerung über den Schub ist
  wirkungslos. Die Differenzsteuerung wirkt deshalb über die Drehzahl.
- **Gier ist schwach.** Das Gyroskopmoment der Gegenrotationspaare hebt sich
  auf; das Giermoment ist rund sechsmal kleiner als das Rollmoment.
- Kein Rotor-Wind-Interaktion (Downwash auf das Flügelblatt), kein
  Transition-Shedding, keine Akku-/Spannungsdynamik.
