# 02_Aerodynamik

Aerodynamische Analyse und Modellbildung.

## Inhalt

| Ordner/Datei | Zweck |
| --- | --- |
| **XFLR5_Profile/** | Profil-Koordinaten (.dat) für Wortmann FX 63-137, Vergleichsprofile |
| **XFLR5_Polaren/** | XFLR5-Polaren-Analysen (Cl/Cd/Cm über alpha bei verschiedenen Re) |
| **OpenVSP_Modell/** | OpenVSP-Modell-Dateien (.vsp3) für das Gesamtdrohnen-Modell |
| **OpenVSP_Analysen/** | VSPAERO-Ergebnisse (Sweeps, Polaren) + `Auswertung.md` |
| **XFLR5-Profil-Vergleich-Input.md** | Vorbereitete Eingabeparameter für Profil-Vergleich (3 Profile × 5 Re-Zahlen × α-Sweep) |
| **../12_Skripte_Tools/Python_Simulationen/** | 6-DOF-Simulation + interaktiver 3D-Viewer |

## Workflow

1. **Profil-Auswahl:** XFLR5-Polaren für Re=300.000 berechnen
2. **3D-Analyse:** Profil-Polaren in OpenVSP-Modell einspeisen
3. **Stabilität:** VSPAERO-Cma vs. alpha, Neutralpunkt-Bestimmung
4. **Validierung:** Vergleich mit empirischen Werten (UIUC-Datenbank)

## Aktive Profile

- **Wortmann FX 63-137** (Hauptwahl für Flügel)
- Vergleich: NACA 4412 mod. (Fallback), MH 114 (Alternative)

## Stand 2026-12-21: Simulation des Doppelrumpf-Quadplans

`../12_Skripte_Tools/Python_Simulationen/` enthält die auswertbare Simulation:
VSPAERO-Sweeps (α, β, nur Flügel, nur Leitwerke) → BEMT-Rotoren → 6-DOF →
interaktiver 3D-Viewer. Auswertung: [`OpenVSP_Analysen/Auswertung.md`](OpenVSP_Analysen/Auswertung.md).

### Befund 1 — Schwebefaktor mit den modellierten Rotoren nicht erreichbar

Die vier Hub-Rotoren des OpenVSP-Modells (D = 0,21 m vorn, 0,17 m hinten,
3 Blätter) liefern bei 9 996 rpm (14S × KV170) zusammen **78,4 N = 0,50 ×
Gewicht**. Der Zielwert aus `AGENTS.md` (2,10 ×) ist mit diesen
Durchmessern nicht erreichbar — die Drohne sinkt.

Die Rechnung stützt sich auf ein BEMT-Modell, das gegen die
T-Motor-Herstellerdaten für den P60 KV170 validiert ist (Schub −1,7 % und
+2,9 %, elektrische Leistung +5,7 % und +7,4 %).

### Befund 2 — Der 2,10×-Wert stammt aus 22-Zoll-Props

4 × 8,4 kg = 33,6 kg ≈ 2,10 × 16 kg. Die 8,4 kg sind der Herstellerwert des
**P60 KV170 mit 22 × 6,6CF-Prop** (22 Zoll = 0,559 m). Die 2,10 × sind also
mit 22-Zoll-Props gerechnet, nicht mit den 0,21 m im OpenVSP-Modell.

Nachrechnung mit 22-Zoll-Props und 48 V: 80,2 N je Rotor (Hersteller 82,5 N)
→ 320,9 N = **2,04 × Gewicht**. Mit 14S sind es 148 N je Rotor = 3,78 ×.

### Befund 3 — Flügel trägt unter 25 m/s nicht

Bei V = 25 m/s benötigt der Gleichgewichtspunkt α = 8,7° (CL = 1,39). Unter
25 m/s steigt der nötige Anstellwinkel über 12° und damit über den
gemessenen VSPAERO-Bereich hinaus. Die Aussage ist damit nicht „stallt bei
α = x", sondern: mit dieser Flügelbesetzung ist ein langsamerer Flug nicht
fliegbar.

### Befund 4 — Motor-/Akku-Kombination prüfen

`AGENTS.md` nennt einen **MN501-S KV340**. T-Motor führt für die MN501-S die
Varianten KV240, KV300 und KV360 — **KV340 gibt es nicht**. Der P60 KV170
ist laut Hersteller für 6–14S spezifiziert (bis 1 800 W, 38 A).

### Offene Punkte

- Rotordurchmesser im OpenVSP-Modell an die gewählte Prop-Besetzung anpassen
  (oder den Schwebefaktor in `AGENTS.md` korrigieren)
- Akkuspannung und Dauerleistung der 4 Hub-Motoren prüfen: Schweben bei
  1,0 × kostet ideal 3 708 W, mit η = 0,70 rund 5 300 W
- Prop-Durchmesser gegen die 1,90-m-Spannweite und die Rumpfgeometrie prüfen
