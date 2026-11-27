"""Add the prBoundary (235/4) to the nfc_afe_ana GDS top cell, matching the LEF SIZE (origin 0,0)."""
import re, sys, gdstk
gds, lef = sys.argv[1], sys.argv[2]
sx, sy = map(float, re.search(r"SIZE\s+(\S+)\s+BY\s+(\S+)", open(lef).read()).groups())
assert re.search(r"ORIGIN\s+0\.000\s+0\.000", open(lef).read()), "LEF origin must be 0 0"
lib = gdstk.read_gds(gds)
top = lib.top_level()[0]
if top.name != "nfc_afe_ana":          # magic names the cell after the save path
    top.name = "nfc_afe_ana"
top.polygons[:] = [p for p in top.polygons if not (p.layer == 235 and p.datatype == 4)]
top.add(gdstk.rectangle((0, 0), (sx, sy), layer=235, datatype=4))
lib.write_gds(gds)
print(f"prBoundary 0 0 {sx} {sy} added to {gds}")
