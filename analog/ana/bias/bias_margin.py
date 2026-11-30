#!/usr/bin/env python3
"""Saturation margin of every MOSFET in nfc_envpd (schematic) at rest (field on, no carrier), PVT sweep.
Margin = |Vds| - |Vdsat| (ngspice BSIM4 op point). Usage: python3 bias_margin.py > bias_margin.txt
MODEL_LIB as in corners_v7.py ("" = full PDK lib)."""
import subprocess, tempfile, re, os, sys, collections
HERE = os.path.dirname(os.path.abspath(__file__))
MODEL_LIB = os.environ.get("MODEL_LIB", "/home/claude/pdk/san/models/red_{c}.lib.spice")
PDKLIB = os.environ.get("PDK_ROOT", "/foss/pdks") + "/sky130A/libs.tech/ngspice/sky130.lib.spice"
ENV = os.path.abspath(f"{HERE}/../nfc_envpd.spice")
ANALOG = ["b1","b2","b3","b4","s1","s2","s3","ef","e0","ez","z0","el","l0","fp","ezf","zf0","et","e1","e2","e3","e4","g1","g2"]
MODES = {"ad": ("vdd", "0", "0"), "fl": ("0", "vdd", "0"), "fh": ("0", "0", "vdd")}
def op(c, t, v, mode):
    d = tempfile.mkdtemp(dir="/tmp")
    open(f"{d}/.spiceinit", "w").write("set ngbehavior=hsa\nset ng_nomodcheck\nset skywaterpdk\n")
    lib = (".include " + MODEL_LIB.format(c=c)) if MODEL_LIB else (".lib " + PDKLIB + " " + c)
    a, l, h = MODES[mode]
    open(f"{d}/tb.spice", "w").write(f"""* bias margin
{lib}
.include {ENV}
.option temp={t}
VDD vdd 0 {v}
VIN pin 0 {v/2}
Rpad pin pad 500
X1 pad pe tmx 0 0 0 0 0 0 0 {a} {l} {h} vdd 0 nfc_envpd
.control
op
show m : vds vdsat vgs vth id
.endc
.end
""")
    o = subprocess.run(["ngspice", "-b", "tb.spice"], cwd=d, capture_output=True, text=True).stdout
    # 'show' prints blocks: a header line of device names then rows 'param v1 v2 ...'
    res = {}; names = None
    for ln in o.splitlines():
        t_ = ln.split()
        if not t_: continue
        if t_[0] == "device": names = t_[1:]; continue
        if names and t_[0] in ("vds", "vdsat", "vgs", "vth", "id") and len(t_) == len(names) + 1:
            for n, x in zip(names, t_[1:]):
                try: res.setdefault(n, {})[t_[0]] = float(x)
                except ValueError: pass
    return res
ANALOG = {"b1":"bias diode","b2":"bias x8 (Rb)","b3":"bias PMOS mirror","b4":"bias PMOS mirror","ef":"peak follower",
          "e0":"follower sink","ez":"vz replica follower","z0":"vz replica sink","el":"vzl offset replica","l0":"vzl sink",
          "fp":"fixed-tap PMOS source","ezf":"vzf replica follower","zf0":"vzf sink","et":"comparator tail",
          "e1":"comparator input (thr)","e2":"comparator input (env)","e3":"comparator mirror (diode)","e4":"comparator mirror (out)",
          "g1":"gain stage NMOS","g2":"gain stage PMOS load","s1":"start-up pull-up","s2":"start-up sense","s3":"start-up kick"}
def short(n0):
    p = n0.split(".")
    return p[2][1:] if len(p) >= 4 else None     # m.x1.xef.msky130... -> ef ; subckt devices (m.x1.xs.xp1...) -> None
def main():
    pts = [(c, t, v) for c in ("tt", "ss", "ff", "sf", "fs") for t in (-40, 27, 125) for v in (1.62, 1.8, 1.98)]
    W = {}; N = {}; NEG = collections.Counter(); TOT = collections.Counter()
    for mode in ("ad", "fl", "fh"):
        for c, t, v in pts:
            r = op(c, t, v, mode)
            if not r: print("FAILED", c, t, v, mode, file=sys.stderr); continue
            for n0, p in r.items():
                n = short(n0)
                if n not in ANALOG: continue
                m = abs(p["vds"]) - abs(p["vdsat"]); TOT[n] += 1; NEG[n] += m < 0
                if (c, t, v, mode) == ("tt", 27, 1.8, "ad"): N[n] = (m, p["id"], p["vds"], p["vdsat"])
                if n not in W or m < W[n][0]: W[n] = (m, f"{c} {t} C {v} V {mode}")
    print("device|role|tt27 1.8V ad: Id uA|Vds mV|Vdsat mV|margin mV|worst margin mV|worst at|points < 0")
    for n in ANALOG:
        if n not in N: continue
        m, i, vds, vdsat = N[n]
        print(f"{n}|{ANALOG[n]}|{1e6*abs(i):.2f}|{1e3*abs(vds):.0f}|{1e3*abs(vdsat):.0f}|{1e3*m:.0f}|{1e3*W[n][0]:.0f}|{W[n][1]}|{NEG[n]}/{TOT[n]}")
if __name__ == "__main__":
    main()
