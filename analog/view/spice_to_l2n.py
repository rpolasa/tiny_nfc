#!/usr/bin/env python3
"""spice_to_l2n.py - convert a SPICE netlist into a KLayout netlist database (.l2n)
so it can be opened in KLayout's Netlist Browser (which does not read .spice directly).

Inside the iic-osic-tools container (KLayout's own Python, no install needed):
    cd /foss/designs/tiny_nfc_2026/analog/view
    klayout -b -r spice_to_l2n.py -rd src=../spice/nfc_afe.spice -rd dst=diagrams/nfc_afe.l2n
or with the klayout Python package:
    python3 spice_to_l2n.py ../spice/nfc_afe.spice diagrams/nfc_afe.l2n

Then: klayout <any .gds> -> Tools -> Netlist Browser -> Open -> diagrams/nfc_afe.l2n

Cells that the netlist uses but does not define (sky130 standard cells, PDK devices) are
added as empty sub-circuits with their real pin names (A, B, TE, Y, X, Z ...), taken from
$PDK_ROOT/.../sky130_fd_sc_hd.spice when present, else from the table in spice_view.py.
Supply pins are kept (VGND VNB VPB VPWR).
"""
import os, sys, tempfile

try:
    import pya as db                      # running inside KLayout (klayout -b -r ...)
except ImportError:
    import klayout.db as db               # pip install klayout

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from spice_view import parse, included, pdk_pins, read_lines  # noqa: E402


def convert(src, dst):
    subs = parse(src)
    known = dict(subs)
    known.update(included(src))
    pins = pdk_pins()
    used = {k for v in subs.values() for _, k, _, _ in v["inst"] if not k.split()[0] in ("R", "C", "L", "V", "I", "M")}
    stubs = []
    for k in sorted(used):
        if k in known:
            continue
        p = pins.get(k) or pins.get(k.lower())
        if p:
            keys = sorted({t.split("=")[0].lower() for v in subs.values() for _, kk, _, prm in v["inst"]
                           if kk == k for t in prm.split()})
            prm = " ".join(f"{x}=1" for x in keys)
            stubs.append(f".subckt {k} {' '.join(p)} {prm}\n.ends\n")
    tmp = tempfile.NamedTemporaryFile("w", suffix=".spice", delete=False,
                                      dir=os.path.dirname(os.path.abspath(src)))
    tmp.write("* stubs added by spice_to_l2n.py\n" + "".join(stubs))
    tmp.write(f".include {os.path.basename(src)}\n")
    tmp.close()
    try:
        ly = db.Layout()
        top_name = next((k for k in reversed(list(subs)) if k != "top"), "TOP")
        top = ly.create_cell(top_name.upper())
        ly.layer(1, 0)
        l2n = db.LayoutToNetlist(db.RecursiveShapeIterator(ly, top, []))
        l2n.extract_netlist()
        nl = l2n.netlist()
        nl.read(tmp.name, db.NetlistSpiceReader())
        os.makedirs(os.path.dirname(os.path.abspath(dst)), exist_ok=True)
        l2n.write(dst)
    finally:
        os.unlink(tmp.name)
    n = sum(1 for _ in nl.each_circuit())
    print(f"{src} -> {dst}: {n} circuits ({len(stubs)} cell pin stubs added)")


_g = globals()
if "src" in _g and "dst" in _g:            # klayout -b -r spice_to_l2n.py -rd src=... -rd dst=...
    convert(_g["src"], _g["dst"])
elif len(sys.argv) == 3 and sys.argv[1].endswith((".spice", ".sp", ".cir", ".net")):
    convert(sys.argv[1], sys.argv[2])
else:
    print(__doc__)
