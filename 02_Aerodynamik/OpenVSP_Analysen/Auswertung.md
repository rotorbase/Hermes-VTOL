# Doppelrumpf-Quadplane — Auswertung der Simulation

Erzeugt von `12_Skripte_Tools/Python_Simulationen/analyse_vtol.py`.

## 1. Datengrundlage

| Quelle | Werkzeug | Ergebnis |
| --- | --- | --- |
| Geometrie | OpenVSP 3.57.1 (`doppelrumpf_vtol.vsp3`) | 18 Bauteile, OBJ-Export |
| Aerodynamik | VSPAERO 7.2.2 | 4 Sweeps, siehe `02_Aerodynamik/OpenVSP_Analysen/` |
| Rotoren | BEMT (Blade-Element-Momentum-Theory) | validiert gegen Herstellerdaten |
| Masse | `AGENTS.md` | MTOM 16,0 kg (leer 13,72 + Payload 2,28) |

- Gewicht: **16.00 kg = 156.9 N**
- Hauptflügel: S = 0.29545 m², b = 1.9 m, AR = 12.22, c̄ = 0.1562 m
- Hub-Rotoren: 4 × (D = 0,21 m vorn / 0,17 m hinten), Pusher D = 0.2 m

## 2. Validierung des Rotor-Modells

Das BEMT-Modell wird gegen zwei Herstellerdatenpunkte geprüft, bevor es für die Drohne verwendet wird.

| Referenz | T Modell | T Hersteller | Abw. | P Modell | P Hersteller | Abw. |
| --- | --- | --- | --- | --- | --- | --- |
| P60 KV170 + 22x6.6CF (48 V) | 81.1 N | 82.5 N | -1.7 % | 1725 W | 1632 W | +5.7 % |
| P60 KV170 + 20x6CF (48 V) | 63.1 N | 61.3 N | +2.9 % | 1310 W | 1219 W | +7.4 % |

Motorwirkungsgrad für die elektrische Leistung: η = 0,85.

## 3. Schwebeflug-Fähigkeit

- `Rotor_VL_vorn`: D = 0.210 m → T_max = **26.6 N**, P = 2782 W (bei 9996 rpm)
- `Rotor_VR_vorn`: D = 0.210 m → T_max = **26.6 N**, P = 2782 W (bei 9996 rpm)
- `Rotor_VL_hinten`: D = 0.170 m → T_max = **12.6 N**, P = 1050 W (bei 9996 rpm)
- `Rotor_VR_hinten`: D = 0.170 m → T_max = **12.6 N**, P = 1050 W (bei 9996 rpm)

**Summe: 78.4 N = 0.50 × Gewicht** (Zielwert AGENTS.md: 2,10 × = 329.5 N)

Leistung bei Maximalschub: 7663 W an der Welle, 9015 W elektrisch.

Momentantheorie (unabhängig vom Blattmodell):

| Schwebefaktor | Schub | v_induced | P_ideal | P mit η = 0,70 |
| --- | --- | --- | --- | --- |
| 1.00 × | 156.9 N | 23.6 m/s | 3708 W | 5297 W |
| 2.10 × | 329.5 N | 34.2 m/s | 11285 W | 16121 W |

## 4. Aerodynamik (VSPAERO)

### Vollmodell

Sweep: `alpha_v25-sweep-d9c9u475` — 7 Zustände

| α [°] | β [°] | C_L | C_D | L/D | C_Mz (um CG) |
| --- | --- | --- | --- | --- | --- |
| 0.0 | 0.0 | 0.6063 | 0.05118 | 11.85 | +0.000099 |
| 2.0 | 0.0 | 0.8217 | 0.06210 | 13.23 | +0.000100 |
| 4.0 | 0.0 | 1.0153 | 0.07565 | 13.42 | +0.000103 |
| 6.0 | 0.0 | 1.1878 | 0.08958 | 13.26 | +0.000403 |
| 8.0 | 0.0 | 1.3426 | 0.10272 | 13.07 | +0.000513 |
| 10.0 | 0.0 | 1.4741 | 0.11216 | 13.14 | +0.000522 |
| 12.0 | 0.0 | 1.5898 | 0.11689 | 13.60 | +0.000861 |

- dC_L/dα = **0.08184 /°** (theoretisch, linearisiert: 0.09424 /°)
- maximaler L/D im Sweep: **13.60**

### nur Hauptflügel

Sweep: `wing_only-sweep-g9nztq47` — 7 Zustände

| α [°] | β [°] | C_L | C_D | L/D | C_Mz (um CG) |
| --- | --- | --- | --- | --- | --- |
| 0.0 | 0.0 | 0.7125 | 0.03502 | 20.35 | +0.000000 |
| 2.0 | 0.0 | 0.8961 | 0.04440 | 20.18 | -0.000000 |
| 4.0 | 0.0 | 1.0782 | 0.05581 | 19.32 | -0.000000 |
| 6.0 | 0.0 | 1.2584 | 0.06916 | 18.19 | -0.000000 |
| 8.0 | 0.0 | 1.4364 | 0.08434 | 17.03 | -0.000000 |
| 10.0 | 0.0 | 1.6119 | 0.10121 | 15.93 | -0.000000 |
| 12.0 | 0.0 | 1.7846 | 0.11970 | 14.91 | -0.000000 |

### nur Leitwerke

Sweep: `tail_only-sweep-6qygw3t8` — 5 Zustände

| α [°] | β [°] | C_L | C_D | L/D | C_Mz (um CG) |
| --- | --- | --- | --- | --- | --- |
| -8.0 | 0.0 | -0.3980 | 0.04801 | -8.29 | +0.000000 |
| -4.0 | 0.0 | -0.1338 | 0.01347 | -9.94 | +0.000000 |
| 0.0 | 0.0 | 0.0025 | 0.00802 | 0.31 | -0.000000 |
| 4.0 | 0.0 | 0.0084 | 0.00452 | 1.86 | -0.000000 |
| 8.0 | 0.0 | -0.1132 | -0.02410 | 4.70 | +0.000000 |

### Beta-Sweep

Sweep: `beta_v25-sweep-d7wkd1f3` — 5 Zustände

| α [°] | β [°] | C_L | C_D | L/D | C_Mz (um CG) |
| --- | --- | --- | --- | --- | --- |
| 4.0 | -6.0 | 0.9696 | 0.07437 | 13.04 | -0.002281 |
| 4.0 | -3.0 | 1.0033 | 0.07533 | 13.32 | -0.001276 |
| 4.0 | 0.0 | 1.0153 | 0.07565 | 13.42 | +0.000103 |
| 4.0 | 3.0 | 1.0040 | 0.07532 | 13.33 | +0.001572 |
| 4.0 | 6.0 | 0.9656 | 0.07400 | 13.05 | +0.002017 |

## 5. Trimmpunkte

Gleichgewicht: Auftrieb = Gewicht, Anstellwinkel aus dem VSPAERO-Sweep interpoliert.

| V [m/s] | α [°] | C_L | C_D | L/D | Widerstand [N] | Rotorleistung [W] |
| --- | --- | --- | --- | --- | --- | --- |
| 10 | 12.00 | 1.590 | 0.1169 | 13.60 | 2.12 | 21 |
| 12 | 12.00 | 1.590 | 0.1169 | 13.60 | 3.05 | 37 |
| 15 | 12.00 | 1.590 | 0.1169 | 13.60 | 4.76 | 71 |
| 18 | 12.00 | 1.590 | 0.1169 | 13.60 | 6.85 | 123 |
| 20 | 12.00 | 1.590 | 0.1169 | 13.60 | 8.46 | 169 |
| 25 | 8.68 | 1.387 | 0.1059 | 13.10 | 11.98 | 300 |
| 30 | 3.46 | 0.963 | 0.0720 | 13.38 | 11.73 | 352 |

Hinweis: Der Anstellwinkel ist auf den gemessenen Sweep-Bereich begrenzt. Bei V < 25 m/s ist der erforderliche α größer als 12° und damit außerhalb der VSPAERO-Daten — die Drohne kann bei dieser Flügelbesetzung nicht langsamer fliegen.

## 6. Dynamik (6-DOF)

Schwebeflug-Versuch (5 s, Kollektiv = 1,0):

- Höhe: **-3.72 m**
- Sinkgeschwindigkeit: **-0.73 m/s**
- Rotor-Schub: 66.5 N (Gewicht 156.9 N)
- Rotorleistung: 9114 W

Die Drohne sinkt, weil die Rotoren bei Maximaldrehzahl nur 78 N liefern — rund 0.50 × des Gewichts. Der Zielwert 2,10 × aus `AGENTS.md` ist mit den im OpenVSP-Modell hinterlegten Rotordurchmessern nicht erreichbar.

## 7. Geometriemessung (aus dem OBJ-Export)

| Bauteil | X [m] | Y [m] | Z [m] | benetzte Fläche [m²] |
| --- | --- | --- | --- | --- |
| `Fluegel_Haupt` | 0.174 | 1.900 | 0.025 | 0.6129 |
| `Boom_Rechts` | 0.970 | 0.077 | 0.077 | 0.1731 |
| `Boom_Links` | 0.970 | 0.077 | 0.077 | 0.1731 |
| `Rumpf_Mitte` | 0.500 | 0.114 | 0.114 | 0.1505 |
| `Hoehenruder` | 0.135 | 0.482 | 0.013 | 0.1305 |
| `Fin_Links` | 0.235 | 0.057 | 0.164 | 0.0663 |
| `Fin_Rechts` | 0.235 | 0.057 | 0.164 | 0.0663 |
| `Motorpod_VR_vorn` | 0.080 | 0.064 | 0.064 | 0.0136 |
| `Motorpod_VL_vorn` | 0.080 | 0.064 | 0.064 | 0.0136 |
| `Motorpod_VL_hinten` | 0.080 | 0.064 | 0.064 | 0.0136 |
| `Motorpod_VR_hinten` | 0.080 | 0.064 | 0.064 | 0.0136 |
| `Rotor_VR_vorn` | 0.189 | 0.163 | 0.010 | 0.0096 |
| `Rotor_VL_vorn` | 0.189 | 0.163 | 0.010 | 0.0096 |
| `Rotor_Schub_Rumpfende` | 0.010 | 0.156 | 0.180 | 0.0087 |
| `Motorpod_Schub` | 0.090 | 0.040 | 0.040 | 0.0086 |
| `Rotor_VL_hinten` | 0.153 | 0.132 | 0.008 | 0.0063 |
| `Rotor_VR_hinten` | 0.153 | 0.132 | 0.008 | 0.0063 |
| `Pitotrohr` | 0.100 | 0.006 | 0.006 | 0.0014 |

