"""VSPAERO .polar-Parser: liest die echten Solver-Ergebnisse aus Sweep-Verzeichnissen."""
import os, re, json, glob

def parse_polar(path):
    """Return list of dicts, one per data row (VSPAERO schreibt Zeilen + Kopfzeilen)."""
    hdr_idx = None
    lines = open(path, "r", errors="replace").read().splitlines()
    for i, ln in enumerate(lines):
        if re.match(r"\s*Beta\s+.*Mach\s+.*AoA\s+.*Re/1e6", ln):
            hdr_idx = i; break
    if hdr_idx is None:
        return []
    cols = lines[hdr_idx].split()
    rows = []
    for ln in lines[hdr_idx+1:]:
        parts = ln.split()
        if len(parts) < len(cols): continue
        try:
            vals = [float(p) for p in parts[:len(cols)]]
        except ValueError:
            continue
        rows.append(dict(zip(cols, vals)))
    return rows

KEYS = ["Beta","Mach","AoA","Re/1e6","CLtot","CDtot","CSo","L/D","CMoz","CMoy","CMox",
        "CLo","CLi","CDo","CDi","E","LoDw","Ew"]

def collect(root):
    """Alle .polar-Dateien unter root einsammeln, nach AoA sortiert."""
    out = []
    for p in sorted(glob.glob(os.path.join(root, "**", "*.polar"), recursive=True)):
        rows = parse_polar(p)
        for r in rows:
            r["_file"] = os.path.basename(os.path.dirname(p))
            out.append(r)
    return out

if __name__ == "__main__":
    import sys
    root = sys.argv[1]
    rows = collect(root)
    print(f"# {len(rows)} Zeilen aus {root}")
    print(f"{'AoA':>7} {'Beta':>7} {'CLtot':>9} {'CDtot':>9} {'L/D':>9} {'CMoz':>10} {'CMoy':>10} {'CLi':>9} {'CDi':>9}")
    for r in sorted(rows, key=lambda r: (r["Beta"], r["AoA"])):
        print(f"{r['AoA']:7.2f} {r['Beta']:7.2f} {r['CLtot']:9.5f} {r['CDtot']:9.5f} {r['L/D']:9.3f} "
              f"{r['CMoz']:10.6f} {r['CMoy']:10.6f} {r['CLi']:9.5f} {r['CDi']:9.5f}")
    with open(os.path.join(root, "polars.json"), "w") as f:
        json.dump([{k: v for k, v in r.items()} for r in rows], f, indent=1)
