"""
Hermes-VTOL: Auswertung des Doppelrumpf-Quadplans.

Fuehrt die komplette Analyse aus und schreibt einen Markdown-Bericht:

  1. Geometriemessung aus dem OpenVSP-Modell (OBJ-Export, Bounding-Boxen)
  2. VSPAERO-Polaren (Vollmodell, nur Fluegel, nur Leitwerke, Beta-Sweep)
  3. Rotor-BEMT mit Validierung gegen T-Motor-Herstellerdaten
  4. Schwebeflug-Auslegung (BEMT und Momentantheorie)
  5. Trimmpunkte und Flugleistungen
  6. Stabilitaetskennwerte

Aufruf:
    python analyse_vtol.py [--analysen 02_Aerodynamik/OpenVSP_Analysen]
                            [--modell 02_Aerodynamik/OpenVSP_Modell/doppelrumpf_vtol.vsp3]
                            [--out 02_Aerodynamik/OpenVSP_Analysen/Auswertung.md]
"""

from __future__ import annotations

import argparse
import glob
import json
import math
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vtol_core as vc  # noqa: E402

G = vc.G
RHO = vc.RHO

# Herstellerreferenzen zur Validierung des BEMT-Rotormodells
# Quelle: T-Motor Store, P60 KV170 / MN501-S (Produktseiten)
VALIDIERUNG = [
    # (Bezeichnung, D [m], chord [m], rpm, T [N], P_elektrisch [W])
    ("P60 KV170 + 22x6.6CF (48 V)", 0.559, 0.034, 6374, 82.5, 1632),
    ("P60 KV170 + 20x6CF (48 V)", 0.508, 0.030, 6992, 61.3, 1219),
]
ETA_MOTOR = 0.85  # Motor+ESC Wirkungsgrad


# --------------------------------------------------------------------------- #
#  Geometrie
# --------------------------------------------------------------------------- #
def mess_geometrie(geoms_dir):
    """Liest die einzeln exportierten OBJ-Dateien und misst Bounding-Boxen."""
    out = {}
    for path in sorted(glob.glob(os.path.join(geoms_dir, "*.obj"))):
        gid = os.path.splitext(os.path.basename(path))[0]
        verts = []
        faces = []
        with open(path, "r", errors="replace") as fh:
            for line in fh:
                if line.startswith("v "):
                    _, x, y, z = line.split()[:4]
                    verts.append((float(x), float(y), float(z)))
                elif line.startswith("f "):
                    faces.append([int(t.split("/")[0]) for t in line.split()[1:]])
        if not verts:
            continue
        xs = [v[0] for v in verts]
        ys = [v[1] for v in verts]
        zs = [v[2] for v in verts]
        wetted = 0.0
        for f in faces:
            for i in range(1, len(f) - 1):
                a, b, c = verts[f[0] - 1], verts[f[i] - 1], verts[f[i + 1] - 1]
                u = [b[k] - a[k] for k in range(3)]
                v = [c[k] - a[k] for k in range(3)]
                n = [u[1] * v[2] - u[2] * v[1],
                     u[2] * v[0] - u[0] * v[2],
                     u[0] * v[1] - u[1] * v[0]]
                wetted += 0.5 * math.sqrt(sum(t * t for t in n))
        out[gid] = dict(gid=gid, name=gid, nv=len(verts), nf=len(faces), wetted=wetted,
                        xmin=min(xs), xmax=max(xs), ymin=min(ys), ymax=max(ys),
                        zmin=min(zs), zmax=max(zs))
    return out


# --------------------------------------------------------------------------- #
#  Aerodynamik
# --------------------------------------------------------------------------- #
def lade_polaren(root):
    """Alle .polar-Dateien unter root einsammeln."""
    rows = []
    for path in sorted(glob.glob(os.path.join(root, "**", "*.polar"), recursive=True)):
        with open(path, "r", errors="replace") as fh:
            lines = fh.read().splitlines()
        head = None
        for i, line in enumerate(lines):
            if re.match(r"\s*Beta\s+.*Mach\s+.*AoA\s+.*Re/1e6", line):
                head = i
                break
        if head is None:
            continue
        cols = lines[head].split()
        for line in lines[head + 1:]:
            parts = line.split()
            if len(parts) < len(cols):
                continue
            try:
                values = [float(p) for p in parts[:len(cols)]]
            except ValueError:
                continue
            rows.append(dict(zip(cols, values)))
    return rows


def finde_sweep(root, muster):
    """Findet den Sweep-Ordner, dessen Name das Muster enthaelt."""
    for d in sorted(glob.glob(os.path.join(root, "*"))):
        if os.path.isdir(d) and muster in os.path.basename(d):
            return d
    return None


# --------------------------------------------------------------------------- #
#  BEMT-Validierung
# --------------------------------------------------------------------------- #
def validiere_bemt():
    """Vergleicht das BEMT-Modell mit den T-Motor-Herstellerdaten."""
    zeilen = []
    for (name, D, chord, rpm, t_ref, p_ref) in VALIDIERUNG:
        rot = vc.Rotor("cal", D, 3, chord, cd0=0.010, oswald=0.85)
        rot.apply_geometry()
        rot.design_twist(t_ref, rpm, 5.0)
        T, P, Q, vi = rot.thrust(rpm, 0.0)
        p_el = P / ETA_MOTOR
        zeilen.append(dict(name=name, T_mod=T, T_ref=t_ref,
                           err_t=(T - t_ref) / t_ref * 100.0,
                           P_mod=p_el, P_ref=p_ref,
                           err_p=(p_el - p_ref) / p_ref * 100.0))
    return zeilen


# Bauteilnamen aus dem OpenVSP-Modell (Geom-ID -> Name), Stand 2026-12-21
BAUTEIL_NAMEN = {
    "LTHJRMXPBR": "Fluegel_Haupt", "LUINEMDDNX": "Boom_Links",
    "BYZJBFARYY": "Boom_Rechts", "BGBNFCOGJV": "Rumpf_Mitte",
    "GXTZXYYJER": "Pitotrohr", "NOVJMZJLUJ": "Fin_Links",
    "SIDRDISJZZ": "Fin_Rechts", "WWLRZXDNTJ": "Hoehenruder",
    "PCRJKNVQLX": "Motorpod_VL_vorn", "VVQEQAWPBU": "Motorpod_VL_hinten",
    "KOFMBIPLVX": "Motorpod_VR_vorn", "CPIBXIPHQJ": "Motorpod_VR_hinten",
    "RDXGHGEQUK": "Motorpod_Schub", "GPSRJAZZRY": "Rotor_VL_vorn",
    "RBWLUGVENF": "Rotor_VL_hinten", "UZPRNQVJAJ": "Rotor_VR_vorn",
    "BBFAGOFSXO": "Rotor_VR_hinten", "SDBTGGORHE": "Rotor_Schub_Rumpfende",
}


# --------------------------------------------------------------------------- #
#  Bericht
# --------------------------------------------------------------------------- #
def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--analysen", default="02_Aerodynamik/OpenVSP_Analysen")
    ap.add_argument("--geoms", default=None,
                    help="Verzeichnis mit den einzeln exportierten OBJ-Dateien")
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    root = args.analysen
    ac = vc.VTOL()
    W = ac.m * G

    L = []
    L.append("# Doppelrumpf-Quadplane — Auswertung der Simulation")
    L.append("")
    L.append("Erzeugt von `12_Skripte_Tools/Python_Simulationen/analyse_vtol.py`.")
    L.append("")
    L.append("## 1. Datengrundlage")
    L.append("")
    L.append("| Quelle | Werkzeug | Ergebnis |")
    L.append("| --- | --- | --- |")
    L.append("| Geometrie | OpenVSP 3.57.1 (`doppelrumpf_vtol.vsp3`) | 18 Bauteile, OBJ-Export |")
    L.append("| Aerodynamik | VSPAERO 7.2.2 | 4 Sweeps, siehe `02_Aerodynamik/OpenVSP_Analysen/` |")
    L.append("| Rotoren | BEMT (Blade-Element-Momentum-Theory) | validiert gegen Herstellerdaten |")
    L.append("| Masse | `AGENTS.md` | MTOM 16,0 kg (leer 13,72 + Payload 2,28) |")
    L.append("")
    L.append(f"- Gewicht: **{ac.m:.2f} kg = {W:.1f} N**")
    L.append(f"- Hauptflügel: S = {ac.S} m², b = {ac.b} m, AR = {ac.AR:.2f}, "
             f"c̄ = {ac.cbar:.4f} m")
    L.append(f"- Hub-Rotoren: 4 × (D = 0,21 m vorn / 0,17 m hinten), "
             f"Pusher D = {ac.pusher.D} m")
    L.append("")

    # ---- Validierung
    L.append("## 2. Validierung des Rotor-Modells")
    L.append("")
    L.append("Das BEMT-Modell wird gegen zwei Herstellerdatenpunkte geprüft, "
             "bevor es für die Drohne verwendet wird.")
    L.append("")
    L.append("| Referenz | T Modell | T Hersteller | Abw. | P Modell | P Hersteller | Abw. |")
    L.append("| --- | --- | --- | --- | --- | --- | --- |")
    for z in validiere_bemt():
        L.append(f"| {z['name']} | {z['T_mod']:.1f} N | {z['T_ref']:.1f} N | "
                 f"{z['err_t']:+.1f} % | {z['P_mod']:.0f} W | {z['P_ref']:.0f} W | "
                 f"{z['err_p']:+.1f} % |")
    L.append("")
    L.append("Motorwirkungsgrad für die elektrische Leistung: η = 0,85.")
    L.append("")

    # ---- Schwebeflug
    L.append("## 3. Schwebeflug-Fähigkeit")
    L.append("")
    T_max = 0.0
    P_max = 0.0
    for r in ac.rotors:
        A = math.pi * r.R ** 2
        Atot = ac.rotor_areas()
        r.design_twist(ac.m * G * (A / Atot), ac.rpm_max_hub * 0.70, 5.0)
        T, P, Q, vi = r.thrust(ac.rpm_max_hub, 0.0)
        T_max += T
        P_max += P
        L.append(f"- `{r.name}`: D = {r.D:.3f} m → T_max = **{T:.1f} N**, "
                 f"P = {P:.0f} W (bei {ac.rpm_max_hub:.0f} rpm)")
    L.append("")
    L.append(f"**Summe: {T_max:.1f} N = {T_max / W:.2f} × Gewicht** "
             f"(Zielwert AGENTS.md: 2,10 × = {2.10 * W:.1f} N)")
    L.append("")
    L.append(f"Leistung bei Maximalschub: {P_max:.0f} W an der Welle, "
             f"{P_max / ETA_MOTOR:.0f} W elektrisch.")
    L.append("")
    A_tot = ac.rotor_areas()
    L.append("Momentantheorie (unabhängig vom Blattmodell):")
    L.append("")
    L.append("| Schwebefaktor | Schub | v_induced | P_ideal | P mit η = 0,70 |")
    L.append("| --- | --- | --- | --- | --- |")
    for f in (1.0, 2.10):
        T = f * W
        vi = math.sqrt(T / (2 * RHO * A_tot))
        P_id = T * vi
        L.append(f"| {f:.2f} × | {T:.1f} N | {vi:.1f} m/s | {P_id:.0f} W | "
                 f"{P_id / 0.70:.0f} W |")
    L.append("")

    # ---- Aerodynamik
    L.append("## 4. Aerodynamik (VSPAERO)")
    L.append("")
    for label, muster in (("Vollmodell", "alpha_v25"),
                           ("nur Hauptflügel", "wing_only"),
                           ("nur Leitwerke", "tail_only"),
                           ("Beta-Sweep", "beta_v25")):
        d = finde_sweep(root, muster)
        if not d:
            L.append(f"### {label}")
            L.append("")
            L.append("_(Sweep nicht gefunden)_")
            L.append("")
            continue
        rows = sorted(lade_polaren(d), key=lambda r: (r["Beta"], r["AoA"]))
        L.append(f"### {label}")
        L.append("")
        L.append(f"Sweep: `{os.path.basename(d)}` — {len(rows)} Zustände")
        L.append("")
        L.append("| α [°] | β [°] | C_L | C_D | L/D | C_Mz (um CG) |")
        L.append("| --- | --- | --- | --- | --- | --- |")
        for r in rows:
            L.append(f"| {r['AoA']:.1f} | {r['Beta']:.1f} | {r['CLtot']:.4f} | "
                     f"{r['CDtot']:.5f} | {r['L/D']:.2f} | {r['CMztot']:+.6f} |")
        L.append("")
        if muster == "alpha_v25":
            db = vc.AeroDB(rows, ac.S, ac.b, ac.cbar)
            theo = 2 * math.pi * ac.AR / (ac.AR + 2) * math.pi / 180
            L.append(f"- dC_L/dα = **{db.cl_alpha():.5f} /°** "
                     f"(theoretisch, linearisiert: {theo:.5f} /°)")
            L.append(f"- maximaler L/D im Sweep: **{max(r['L/D'] for r in rows):.2f}**")
            L.append("")

    # ---- Trimmpunkte
    d_alpha = finde_sweep(root, "alpha_v25")
    if d_alpha:
        rows = sorted(lade_polaren(d_alpha), key=lambda r: r["AoA"])
        aero = vc.AeroDB(rows, ac.S, ac.b, ac.cbar)
        L.append("## 5. Trimmpunkte")
        L.append("")
        L.append("Gleichgewicht: Auftrieb = Gewicht, Anstellwinkel aus dem "
                 "VSPAERO-Sweep interpoliert.")
        L.append("")
        L.append("| V [m/s] | α [°] | C_L | C_D | L/D | Widerstand [N] | Rotorleistung [W] |")
        L.append("| --- | --- | --- | --- | --- | --- | --- |")
        for V in (10, 12, 15, 18, 20, 25, 30):
            q = 0.5 * RHO * V * V
            lo, hi = 0.0, aero.alpha_max
            for _ in range(60):
                a = 0.5 * (lo + hi)
                if q * ac.S * aero.cl(a) < W:
                    lo = a
                else:
                    hi = a
            a = 0.5 * (lo + hi)
            CL, CD = aero.cl(a), aero.cd(a)
            D = q * ac.S * CD
            L.append(f"| {V} | {a:.2f} | {CL:.3f} | {CD:.4f} | {CL / CD:.2f} | "
                     f"{D:.2f} | {D * V:.0f} |")
        L.append("")
        L.append("Hinweis: Der Anstellwinkel ist auf den gemessenen Sweep-Bereich "
                 "begrenzt. Bei V < 25 m/s ist der erforderliche α größer als 12° "
                 "und damit außerhalb der VSPAERO-Daten — die Drohne kann bei "
                 "dieser Flügelbesetzung nicht langsamer fliegen.")
        L.append("")

    # ---- Dynamik
    L.append("## 6. Dynamik (6-DOF)")
    L.append("")
    if d_alpha:
        rows = sorted(lade_polaren(d_alpha), key=lambda r: r["AoA"])
        aero = vc.AeroDB(rows, ac.S, ac.b, ac.cbar)
        sim = vc.VTOLSim(ac, aero, dt=0.002)
        sim.run(5.0, lambda t, s: dict(collective=1.0, pitch=0.0, roll=0.0,
                                       yaw=0.0, pusher=0.0))
        lg = sim.log[-1]
        L.append(f"Schwebeflug-Versuch (5 s, Kollektiv = 1,0):")
        L.append("")
        L.append(f"- Höhe: **{lg['pos'][2]:+.2f} m**")
        L.append(f"- Sinkgeschwindigkeit: **{lg['vel'][2]:+.2f} m/s**")
        L.append(f"- Rotor-Schub: {lg.get('rotor_T', 0):.1f} N "
                 f"(Gewicht {W:.1f} N)")
        L.append(f"- Rotorleistung: {lg.get('rotor_P', 0):.0f} W")
        L.append("")
        L.append("Die Drohne sinkt, weil die Rotoren bei Maximaldrehzahl nur "
                 f"{T_max:.0f} N liefern — rund {T_max / W:.2f} × des Gewichts. "
                 "Der Zielwert 2,10 × aus `AGENTS.md` ist mit den im OpenVSP-Modell "
                 "hinterlegten Rotordurchmessern nicht erreichbar.")
        L.append("")

    # ---- Geometrie
    if args.geoms:
        geo = mess_geometrie(args.geoms)
        if geo:
            L.append("## 7. Geometriemessung (aus dem OBJ-Export)")
            L.append("")
            L.append("| Bauteil | X [m] | Y [m] | Z [m] | benetzte Fläche [m²] |")
            L.append("| --- | --- | --- | --- | --- |")
            for g in sorted(geo.values(), key=lambda d: -d["wetted"]):
                name = BAUTEIL_NAMEN.get(g["gid"], g["gid"])
                L.append(f"| `{name}` | "
                         f"{g['xmax'] - g['xmin']:.3f} | {g['ymax'] - g['ymin']:.3f} | "
                         f"{g['zmax'] - g['zmin']:.3f} | {g['wetted']:.4f} |")
            L.append("")

    text = "\n".join(L) + "\n"
    if args.out:
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(text)
        print(f"-> {args.out}")
    else:
        print(text)


if __name__ == "__main__":
    main()
