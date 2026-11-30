"""Flat LVS reference netlist from the (parameterised, hierarchical) simulation schematic."""
import sys
from flat import parse, flatten
devs = flatten(parse(sys.argv[1]), sys.argv[2])
subs = parse(sys.argv[1]); pins = subs[sys.argv[2]]["pins"]
o = [f"* flat LVS reference generated from {sys.argv[1]}", f".subckt {sys.argv[2]} " + " ".join(pins)]
for d in devs:
    n = d["inst"].replace(".", "_")
    if d["kind"] == "mos":
        for k in range(d.get("NF", 1)):
            o.append(f"X{n}{'_f%d' % k if d.get('NF', 1) > 1 else ''} {d['d']} {d['g']} {d['s']} {d['b']} {d['model']} W={d['W']} L={d['L']} nf=1 m=1")
    elif d["kind"] == "res":
        o.append(f"X{n} {d['r1']} {d['r2']} {d['b']} {d['model']} l={d['L']} mult=1")
    else:
        o.append(f"X{n} {d['c1']} {d['c2']} {d['model']} W={d['W']} L={d['L']} MF=1")
o.append(".ends")
open(sys.argv[3], "w").write("\n".join(o).replace(" X", " X") + "\n")
