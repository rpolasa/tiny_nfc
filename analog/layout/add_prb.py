"""Finalize the passive macros for LibreLane (magic-version independent):
  1. normalise origin: translate GDS top cell + LEF so the LEF bbox lower-left is (0,0), ORIGIN 0 0
     (magic streamout places the macro GDS origin at the DEF location, ignoring LEF ORIGIN)
  2. nfc_cap1p: grow the abstract by a 2.7 um keep-out ring on every side and obstruct met3 over it
     (capm.5/.8/.11: no unrelated met3/via2/via3 within 2.68 um of the MIM plate); met4 stays open
  3. add a prBoundary (235/4) matching the final LEF SIZE
Run once, right after export_macros.tcl.  Usage: python3 add_prb.py nfc_res320k nfc_cap1p
"""
import sys, re, gdstk

RING = {"nfc_cap1p": 2.7}

def shift_lef(lef, dx, dy):
    def rect(m):
        x0, y0, x1, y1 = (float(v) for v in m.group(1, 2, 3, 4))
        return f"RECT {x0+dx:.3f} {y0+dy:.3f} {x1+dx:.3f} {y1+dy:.3f} ;"
    lef = re.sub(r"RECT\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)\s*;", rect, lef)
    return re.sub(r"ORIGIN\s+\S+\s+\S+\s*;", "ORIGIN 0.000 0.000 ;", lef)

for name in sys.argv[1:]:
    lef = open(f"{name}.lef").read()
    if "# finalized" in lef:
        print(f"{name}: already finalized"); continue
    ox, oy = map(float, re.search(r"ORIGIN\s+(\S+)\s+(\S+)", lef).groups())
    sx, sy = map(float, re.search(r"SIZE\s+(\S+)\s+BY\s+(\S+)", lef).groups())
    r = RING.get(name, 0.0)
    dx, dy = ox + r, oy + r
    SX, SY = sx + 2 * r, sy + 2 * r
    lef = shift_lef(lef, dx, dy)
    lef = re.sub(r"SIZE\s+\S+\s+BY\s+\S+\s*;", f"SIZE {SX:.3f} BY {SY:.3f} ;", lef)
    if r:
        lef = lef.replace("  OBS\n", f"  OBS\n      LAYER met3 ;\n        RECT 0.000 0.000 {SX:.3f} {SY:.3f} ;\n", 1)
    lef = lef.replace(f"MACRO {name}\n", f"MACRO {name}\n  # finalized by add_prb.py\n", 1)
    open(f"{name}.lef", "w").write(lef)
    lib = gdstk.read_gds(f"{name}.gds")
    top = [c for c in lib.top_level() if c.name == name][0]
    for p in top.polygons: p.translate(dx, dy)
    for ref in top.references: ref.origin = (ref.origin[0] + dx, ref.origin[1] + dy)
    for l in top.labels: l.origin = (l.origin[0] + dx, l.origin[1] + dy)
    top.filter([(235, 4)], remove=True)
    top.add(gdstk.rectangle((0, 0), (SX, SY), layer=235, datatype=4))
    lib.write_gds(f"{name}.gds")
    print(f"{name}: shifted by ({dx:.3f}, {dy:.3f}), size {SX:.3f} x {SY:.3f}, keep-out ring {r} um")
