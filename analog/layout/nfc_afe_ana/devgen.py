"""Device cell generator for the nfc_afe_ana layout.
Phase 1 (magic): gencell every unique device into a wrapper cell dt_<key>.
Phase 2 (python): read the generated subcell, find terminal metal under each port label.
Phase 3 (magic): add pins (met1 for MOS / res, met3 for MIM via a met4 tab + via3), abstract
                 boundary, write LEF + GDS per wrapper cell."""
import os, re, sys, json, math, subprocess
from flat import parse, flatten
HERE = os.path.dirname(os.path.abspath(__file__))
PDK = os.environ.get("PDK_ROOT", "/foss/pdks")
RC = f"{PDK}/sky130A/libs.tech/magic/sky130A.magicrc"
OUT = f"{HERE}/cells"
SCALE = 0.005   # um per internal unit (magscale 1 2)

def key(d):
    if d["kind"] == "mos":
        t = d["model"].split("__")[1]
        tag = {"nfet_01v8": "n", "pfet_01v8": "p", "nfet_01v8_lvt": "nl", "pfet_01v8_lvt": "pl"}[t]
        nf = d.get("NF", 1)
        return (f"{tag}_w{d['W']:g}_l{d['L']:g}" + (f"_nf{nf}" if nf > 1 else "")).replace(".", "p")
    if d["kind"] == "res":
        return f"r_l{d['L']:g}".replace(".", "p")
    return f"c_w{d['W']:g}".replace(".", "p")

def gen_params(d):
    if d["kind"] == "mos":
        return (d["model"], f"w {d['W']} l {d['L']} nf {d.get('NF', 1)} guard 1 glc 1 grc 1 gtc 1 gbc 1 topc 1 botc 0 "
                f"viagb 100 full_metal 1 doports 1")
    if d["kind"] == "res":
        # 2-segment snake (rpm.1 needs the merged urpm of >= 2 strips; 3+ segment snakes fail rpm.1);
        # the bend adds 1.33 um of effective length, so seg = (L - 1.33) / 2 extracts to L
        L = d["L"]; nx = 2; seg = round((L - 1.33) / 2, 2)
        return (d["model"], f"w 0.35 l {seg} nx {nx} snake 1 guard 1 viagb 100 full_metal 1 vias 1 doports 1")
    return (d["model"], f"w {d['W']} l {d['L']} nx 1 ny 1 doports 1")

def magic(script, cwd):
    p = subprocess.run(["magic", "-dnull", "-noconsole", "-rcfile", RC, script], cwd=cwd,
                       capture_output=True, text=True)
    return p.stdout + p.stderr

def read_mag(path):
    """layers -> list of rects (internal units), labels -> (layer, x, y, name, port#)"""
    lay, rects, labs = None, {}, []
    lines = open(path).read().split("\n")
    for i, ln in enumerate(lines):
        m = re.match(r"<< (\S+) >>", ln)
        if m: lay = m.group(1); continue
        t = ln.split()
        if t and t[0] == "rect" and lay not in ("checkpaint", "labels", "properties"):
            rects.setdefault(lay, []).append(tuple(int(v) for v in t[1:5]))
        if t and t[0] == "rlabel":
            labs.append((t[1], int(t[2]), int(t[3]), t[7]))
        if t and t[0] == "use":
            pass
    return rects, labs

def wrapper_info(cell):
    """subcell name + transform of the device instance inside wrapper cell"""
    txt = open(f"{OUT}/{cell}.mag").read()
    sub = re.search(r"^use (\S+)\s+xdev", txt, re.M).group(1)
    tr = [int(v) for v in re.search(r"^transform (.*)$", txt, re.M).group(1).split()]
    if not re.search(r"^magscale 1 2", txt, re.M):     # wrapper stored in lambda (0.01 um) units
        tr[2] *= 2; tr[5] *= 2
    return sub, tr

def xf(tr, x, y):
    a, b, c, d, e, f = tr
    return a * x + b * y + c, d * x + e * y + f

def phase1(types):
    os.makedirs(OUT, exist_ok=True)
    s = []
    for k, d in types.items():
        model, par = gen_params(d)
        s += [f"load dt_{k} -force", "box 0 0 0 0",
              f"magic::gencell sky130::{model} xdev {par}",
              "select top cell", "expand", "writeall force"]
    s.append("quit -noprompt")
    open(f"{OUT}/p1.tcl", "w").write("\n".join(s) + "\n")
    return magic("p1.tcl", OUT)

def contains(r, x, y):
    return r[0] <= x <= r[2] and r[1] <= y <= r[3]

def phase2(types):
    info = {}
    for k, d in types.items():
        cell = f"dt_{k}"
        sub, tr = wrapper_info(cell)
        rects, labs = read_mag(f"{OUT}/{sub}.mag")
        allr = [xf(tr, r[0], r[1]) + xf(tr, r[2], r[3]) for L, rs in rects.items() for r in rs]
        bb = [min(min(r[0], r[2]) for r in allr), min(min(r[1], r[3]) for r in allr),
              max(max(r[0], r[2]) for r in allr), max(max(r[1], r[3]) for r in allr)]
        pins = {}
        mf = None
        if d["kind"] == "mos" and d.get("NF", 1) > 1:
            dc = [r for L2, rs in rects.items() if L2 in ("ndiffc", "pdiffc") for r in rs]
            xs = sorted({(r[0] + r[2]) // 2 for r in dc})
            m1 = rects.get("metal1", [])
            cols = []
            for xc in xs:
                rr = [r for r in m1 if r[0] <= xc <= r[2] and (r[3] - r[1]) > 200]
                ys = [r[1] for r in m1 if r[0] <= xc <= r[2]] + [r[3] for r in m1 if r[0] <= xc <= r[2]]
                cols.append((xc, min(ys), max(ys)))
            gl = [(x, y) for (L2, x, y, n) in labs if n.startswith("G")]
            gy = gl[0][1]
            gpads = [r for r in m1 if r[1] <= gy <= r[3] and (r[3] - r[1]) < 120]
            g = (min(r[0] for r in gpads), min(r[1] for r in gpads), max(r[2] for r in gpads), max(r[3] for r in gpads))
            T = lambda x, y: xf(tr, x, y)
            mf = dict(cols=[(T(c[0], c[1])[0], T(c[0], c[1])[1], T(c[0], c[2])[1]) for c in cols],
                      gate=T(g[0], g[1]) + T(g[2], g[3]))
            labs = [l for l in labs if l[3] == "B"]
        for (L, x, y, name) in labs:
            if d["kind"] == "cap":
                pins[name] = (L, x, y)
                continue
            m1 = rects.get("metal1", []) + rects.get("viali", [])
            seed = [r for r in m1 if contains(r, x, y)]
            if not seed:
                raise SystemExit(f"{cell}: no metal1 under label {name}")
            comp = set(seed); grow = True
            while grow:
                grow = False
                for r in m1:
                    if r not in comp and any(r[0] <= c[2] and c[0] <= r[2] and r[1] <= c[3] and c[1] <= r[3] for c in comp):
                        comp.add(r); grow = True
            r = (min(c[0] for c in comp), min(c[1] for c in comp), max(c[2] for c in comp), max(c[3] for c in comp))
            p0, p1 = xf(tr, r[0], r[1]), xf(tr, r[2], r[3])
            pins[name] = ("metal1", min(p0[0], p1[0]), min(p0[1], p1[1]), max(p0[0], p1[0]), max(p0[1], p1[1]))
        info[k] = dict(cell=cell, sub=sub, tr=tr, bbox=bb, pins=pins, kind=d["kind"], mf=mf,
                       well="nwell" if "nwell" in rects else "pwell",
                       m3=[xf(tr, r[0], r[1]) + xf(tr, r[2], r[3]) for r in rects.get("metal3", [])],
                       m4=[xf(tr, r[0], r[1]) + xf(tr, r[2], r[3]) for r in rects.get("metal4", [])],
                       cap=[xf(tr, r[0], r[1]) + xf(tr, r[2], r[3]) for r in rects.get("mimcap", [])],
                       v3=[xf(tr, r[0], r[1]) + xf(tr, r[2], r[3]) for r in rects.get("via3", [])],
                       mcc=[xf(tr, r[0], r[1]) + xf(tr, r[2], r[3]) for r in rects.get("mimcapcontact", [])])
    return info

if __name__ == "__main__" and len(sys.argv) == 3:
    devs = flatten(parse(sys.argv[1]), sys.argv[2])
    types = {}
    for d in devs:
        types.setdefault(key(d), d)
    print(len(types), "device types")
    o = phase1(types)
    if "rror" in o: print(o[-3000:])
    info = phase2(types)
    json.dump(dict(info=info, devs=[dict(x, key=key(x)) for x in devs]), open(f"{HERE}/devs.json", "w"), indent=1)
    for k, v in info.items():
        print(k, v["well"], [(n, p[0]) for n, p in v["pins"].items()], [(v["bbox"][2]-v["bbox"][0])*SCALE, (v["bbox"][3]-v["bbox"][1])*SCALE])

# ------------------------------------------------------------------ phase 3
MARG = {"nwell": 0.64, "pwell": 0.30, "res": 0.50}
def um(v): return v * SCALE

def phase3(info):
    s = ["proc pin {name layer x0 y0 x1 y1 idx} {",
         "  box ${x0}um ${y0}um ${x1}um ${y1}um", "  paint $layer",
         "  label $name FreeSans 0.1um 0 0 0 c $layer", "  select area label",
         "  port make $idx", "  port class inout", "  port use signal", "  select clear", "}"]
    geo = {}
    for k, v in info.items():
        c = v["cell"]
        s += [f"load {c}", "select top cell", "expand"]
        x0, y0, x1, y1 = [um(q) for q in v["bbox"]]
        if v.get("mf"):
            mf = v["mf"]; cols = mf["cols"]
            gx0, gy0, gx1, gy1 = [um(q) for q in mf["gate"]]
            s.append(f"box {gx0:.3f}um {gy0:.3f}um {gx1:.3f}um {gy1:.3f}um"); s.append("paint metal1")
            ybot = um(min(c[1] for c in cols)); ytop = um(max(c[2] for c in cols))
            yd = round(ytop - 0.55, 3); ys = round(ybot + 0.55, 3)
            xs_ = [um(c[0]) for c in cols]
            for i, xc in enumerate(xs_):
                yv = yd if i % 2 == 0 else ys
                s += [f"box {xc - 0.13:.3f}um {yv - 0.16:.3f}um {xc + 0.13:.3f}um {yv + 0.16:.3f}um", "paint metal1",
                      f"box {xc - 0.13:.3f}um {yv - 0.13:.3f}um {xc + 0.13:.3f}um {yv + 0.13:.3f}um", "paint via1"]
            dx = [x for i, x in enumerate(xs_) if i % 2 == 0]; sx = [x for i, x in enumerate(xs_) if i % 2 == 1]
            _, a, b, cc, dd = v["pins"]["B"]
            s.append(f"pin b metal1 {um(a):.3f} {um(b):.3f} {um(cc):.3f} {um(dd):.3f} 1")
            s.append(f"box {min(xs_) - 0.16:.3f}um {yd - 0.16:.3f}um {max(xs_) + 0.16:.3f}um {yd + 0.16:.3f}um"); s.append("paint metal2")
            s.append(f"box {min(xs_) - 0.16:.3f}um {ys - 0.16:.3f}um {max(xs_) + 0.16:.3f}um {ys + 0.16:.3f}um"); s.append("paint metal2")
            s.append(f"pin d metal2 {dx[0] + 0.45:.3f} {yd - 0.16:.3f} {dx[0] + 1.05:.3f} {yd + 0.16:.3f} 2")
            s.append(f"pin g metal1 {gx0:.3f} {gy0:.3f} {gx1:.3f} {gy1:.3f} 3")
            s.append(f"pin s metal2 {sx[0] + 0.45:.3f} {ys - 0.16:.3f} {sx[0] + 1.05:.3f} {ys + 0.16:.3f} 4")
            m = MARG[v["well"]]
            bb = (x0 - m, y0 - m, x1 + m, y1 + m)
        elif v["kind"] in ("mos", "res"):
            for i, (n, p) in enumerate(sorted(v["pins"].items()), 1):
                _, a, b, cc, d = p
                s.append(f"pin {n.lower()} metal1 {um(a):.3f} {um(b):.3f} {um(cc):.3f} {um(d):.3f} {i}")
            m = MARG["res"] if v["kind"] == "res" else MARG[v["well"]]
            bb = (x0 - m, y0 - m, x1 + m, y1 + m)
        else:
            cap = [um(q) for q in v["cap"][0]]; cap = [min(cap[0], cap[2]), min(cap[1], cap[3]), max(cap[0], cap[2]), max(cap[1], cap[3])]
            for r in v["cap"][1:]:
                r = [um(q) for q in r]
                cap = [min(cap[0], r[0], r[2]), min(cap[1], r[1], r[3]), max(cap[2], r[0], r[2]), max(cap[3], r[1], r[3])]
            pl = [um(q) for q in v["m3"][0]]
            for r in v["m3"][1:]:
                r = [um(q) for q in r]
                pl = [min(pl[0], r[0], r[2]), min(pl[1], r[1], r[3]), max(pl[2], r[0], r[2]), max(pl[3], r[1], r[3])]
            top = [um(q) for q in v["mcc"][0]]
            top = [min(top[0], top[2]), min(top[1], top[3]), max(top[0], top[2]), max(top[1], top[3])]
            K = 2.75
            kx0, ky0, kx1, ky1 = cap[0] - K, cap[1] - K, cap[2] + K, cap[3] + K
            yc = round((cap[1] + cap[3]) / 2, 2)
            h = 0.3
            # C1 (top plate): met4 tab left + via3 + met3 pad outside the keep-out
            s += [f"box {kx0 - 0.8:.3f}um {yc - h:.3f}um {top[0] + 0.1:.3f}um {yc + h:.3f}um", "paint metal4",
                  f"box {kx0 - 0.66:.3f}um {yc - 0.16:.3f}um {kx0 - 0.34:.3f}um {yc + 0.16:.3f}um", "paint via3"]
            s.append(f"pin c1 metal3 {kx0 - 0.8:.3f} {yc - h:.3f} {kx0 - 0.2:.3f} {yc + h:.3f} 1")
            # C2 (bottom plate): met3 bridge to the right, pin outside the keep-out
            s += [f"box {pl[2] - 0.1:.3f}um {yc - h:.3f}um {kx1 + 0.7:.3f}um {yc + h:.3f}um", "paint metal3"]
            s.append(f"pin c2 metal3 {kx1 + 0.2:.3f} {yc - h:.3f} {kx1 + 0.7:.3f} {yc + h:.3f} 2")
            # keep-out ring (obsm3) around the bottom plate, gap at the bridge
            # keep-out ring for capm.11 is added as met3 routing obstructions in the PnR script
            v["keepout"] = [(kx0, ky0, kx1, pl[1]), (kx0, pl[3], kx1, ky1), (kx0, pl[1], pl[0], pl[3]),
                            (pl[2], pl[1], kx1, yc - h), (pl[2], yc + h, kx1, pl[3])]
            bb = (kx0 - 1.0, ky0, kx1 + 1.0, ky1)
        # snap boundary to the 0.01 um grid (outward)
        bb = (math.floor(bb[0] * 100) / 100, math.floor(bb[1] * 100) / 100, math.ceil(bb[2] * 100) / 100, math.ceil(bb[3] * 100) / 100)
        s.append(f'property FIXED_BBOX "{round(bb[0]*100)} {round(bb[1]*100)} {round(bb[2]*100)} {round(bb[3]*100)}"')
        s += ["select top cell", f"save {c}", f"lef write {c}", f"gds write {c}"]
        geo[k] = dict(cell=c, bbox=bb, keepout=v.get("keepout", []))
    s.append("quit -noprompt")
    open(f"{OUT}/p3.tcl", "w").write("\n".join(s) + "\n")
    o = magic("p3.tcl", OUT)
    return geo, o

if __name__ == "__main__" and len(sys.argv) > 3 and sys.argv[3] == "p3":
    J = json.load(open(f"{HERE}/devs.json"))
    geo, o = phase3(J["info"])
    J["geo"] = geo
    json.dump(J, open(f"{HERE}/devs.json", "w"), indent=1)
    print("\n".join(l for l in o.split("\n") if "rror" in l)[:3000])
