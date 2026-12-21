"""
VSPAERO-Polaren aus den Sweep-Verzeichnissen lesen.

Erwartet: Verzeichnisse mit *.polar-Dateien (VSPAERO-Format) unterhalb von
einem Wurzelverzeichnis, z. B. 02_Aerodynamik/OpenVSP_Analysen/<sweep>/point_*/.

Aufruf:
    python export_polars.py <wurzelverzeichnis> [--json <ausgabedatei>]
"""
import argparse
import glob
import json
import os
import re

# Spalten, die aus dem Polar-Format gelesen werden
KEYS = ["Beta", "Mach", "AoA", "Re/1e6", "CLtot", "CDtot", "CMztot", "CMytot",
        "CSo", "CSi", "CStot", "L/D", "E", "CLi", "CDi", "CLo", "CDo", "LoDw"]


def parse_polar(path):
    """Liest eine VSPAERO-.polar-Datei und liefert eine Liste von Zeilen-Dicts."""
    with open(path, "r", errors="replace") as fh:
        lines = fh.read().splitlines()
    head = None
    for i, line in enumerate(lines):
        if re.match(r"\s*Beta\s+.*Mach\s+.*AoA\s+.*Re/1e6", line):
            head = i
            break
    if head is None:
        return []
    cols = lines[head].split()
    rows = []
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


def collect(root):
    """Alle .polar-Dateien unterhalb von root einsammeln."""
    out = []
    for path in sorted(glob.glob(os.path.join(root, "**", "*.polar"), recursive=True)):
        for row in parse_polar(path):
            row["_file"] = os.path.basename(os.path.dirname(path))
            out.append(row)
    return sorted(out, key=lambda r: (r["Beta"], r["AoA"]))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("root", help="Wurzelverzeichnis der Sweeps")
    ap.add_argument("--json", help="optionale JSON-Ausgabedatei")
    args = ap.parse_args()

    rows = collect(args.root)
    print(f"# {len(rows)} Datenzeilen aus {args.root}")
    print(f"{'AoA':>7} {'Beta':>7} {'CL':>9} {'CD':>9} {'L/D':>8} {'CMz(CG)':>10}")
    for r in rows:
        print(f"{r['AoA']:7.2f} {r['Beta']:7.2f} {r['CLtot']:9.5f} "
              f"{r['CDtot']:9.5f} {r['L/D']:8.3f} {r['CMztot']:10.6f}")
    if args.json:
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump(rows, fh, indent=1)
        print(f"-> {args.json}")


if __name__ == "__main__":
    main()
