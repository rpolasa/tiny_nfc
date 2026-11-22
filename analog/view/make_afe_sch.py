#!/usr/bin/env python3
"""make_afe_sch.py - hand-placed, fully wired Xschem schematics of the tiny_nfc AFE.

    cd /foss/designs/tiny_nfc_2026/analog/xschem
    python3 ../view/make_afe_sch.py            # writes nfc_afe / nfc_schmitt / nfc_res320k / nfc_cap1p .sch + .sym
    xschem nfc_afe.sch

Same circuit as analog/spice/nfc_afe.spice (same instance and net names). Signals are
drawn as wires from pin to pin; only supplies (VDD / VSS) use labels. Internal nets carry
name labels (g1 a1 rfm q d1..d8 pls hi vt p lo sn rn qb) so the Xschem netlist keeps the
node names used by tb_afe.spice (e.g. v(xafe.vt)).
Check: xschem -n -s -q --no_x -o /tmp nfc_afe.sch and compare with nfc_afe.spice.
"""
import argparse, os, re

LIB_DEFAULT = os.path.join(os.environ.get("PDK_ROOT", "/foss/pdks"), os.environ.get("PDK", "sky130A"),
                           "libs.tech/xschem")
HDR = ["v {xschem version=3.4.4 file_version=1.2}", "G {}", "K {}", "V {}", "S {}", "E {}"]


def rot(r, f, x, y):
    """Xschem ROTATION() about the origin (flip first, then rot 0..3)."""
    x = -x if f else x
    return [(x, y), (-y, x), (-x, -y), (y, -x)][r]


def sym_pins(path):
    pins = {}
    for ln in open(path):
        m = re.match(r"B 5 (\S+) (\S+) (\S+) (\S+) \{name=(\w+)", ln)
        if m:
            x1, y1, x2, y2 = map(float, m.groups()[:4])
            pins[m.group(5)] = ((x1 + x2) / 2, (y1 + y2) / 2)
    return pins


# ---------------------------------------------------------------- own symbols
SYMS = {
    "nfc_res320k": {
        "pins": [("r0", -40, 0), ("r1", 40, 0), ("vsub", 0, -30)],
        "draw": ["L 4 -40 0 -20 0 {}", "L 4 20 0 40 0 {}", "L 4 0 -30 0 -14 {}",
                 "P 4 6 -20 0 -15 -8 -5 8 5 -8 15 8 20 0 {}",
                 "T {r0} -38 4 0 0 0.15 0.15 {}", "T {r1} 38 4 0 1 0.15 0.15 {}",
                 "T {vsub} 3 -28 0 0 0.15 0.15 {}",
                 "T {320k xhigh_po} -24 12 0 0 0.18 0.18 {}", "T {@name} -24 24 0 0 0.2 0.2 {}"]},
    "nfc_cap1p": {
        "pins": [("c0", -30, 0), ("c1", 30, 0)],
        "draw": ["L 4 -30 0 -5 0 {}", "L 4 5 0 30 0 {}", "L 4 -5 -15 -5 15 {}", "L 4 5 -15 5 15 {}",
                 "T {c0 met3} -30 4 0 0 0.13 0.13 {}", "T {c1 met4} 30 4 0 1 0.13 0.13 {}",
                 "T {1p MIM} -16 -30 0 0 0.18 0.18 {}", "T {@name} -16 18 0 0 0.2 0.2 {}"]},
    "nfc_schmitt": {
        "pins": [("in", -40, 0), ("out", 40, 0), ("VDD", 0, -30), ("VSS", 0, 30)],
        "draw": ["P 4 4 -20 -20 20 0 -20 20 -20 -20 {}", "L 4 -40 0 -20 0 {}", "L 4 20 0 40 0 {}",
                 "L 4 0 -30 0 -10 {}", "L 4 0 30 0 10 {}",
                 "P 4 4 -15 5 -5 5 -5 -5 2 -5 {}", "P 4 4 -12 5 -2 5 -2 -5 5 -5 {}",
                 "T {@name} 6 12 0 0 0.2 0.2 {}", "T {schmitt} -20 -34 0 0 0.18 0.18 {}"]},
}
DIRS = {"in": "in", "out": "out", "rf_in": "in", "lm_in": "in", "clk_out": "out", "pause_out": "out"}


def write_own_sym(outdir, name):
    s = SYMS[name]
    L = ["v {xschem version=3.4.4 file_version=1.2}", "G {}",
         'K {type=subcircuit\nformat="@name @pinlist @symname"\ntemplate="name=x1"\n}', "V {}", "S {}", "E {}"]
    for p, x, y in s["pins"]:
        L.append(f"B 5 {x - 2.5} {y - 2.5} {x + 2.5} {y + 2.5} {{name={p} dir={DIRS.get(p, 'inout')}}}")
    L += s["draw"]
    open(os.path.join(outdir, name + ".sym"), "w").write("\n".join(L) + "\n")


def write_afe_sym(outdir):
    left, right, bot = ["rf_in", "lm_in"], ["clk_out", "pause_out", "lm_pad"], ["VDD", "VSS"]
    order = ["rf_in", "lm_pad", "clk_out", "pause_out", "lm_in", "VDD", "VSS"]
    pos = {"rf_in": (-100, -20), "lm_in": (-100, 20), "clk_out": (100, -20), "pause_out": (100, 0),
           "lm_pad": (100, 20), "VDD": (-20, 60), "VSS": (20, 60)}
    L = ["v {xschem version=3.4.4 file_version=1.2}", "G {}",
         'K {type=subcircuit\nformat="@name @pinlist @symname"\ntemplate="name=x1"\n}', "V {}", "S {}", "E {}",
         "P 4 5 -80 -40 80 -40 80 40 -80 40 -80 -40 {}"]
    for p in order:
        x, y = pos[p]
        d = "in" if p in left else ("out" if p in right else "inout")
        if p == "lm_pad":
            d = "inout"
        L.append(f"B 5 {x - 2.5} {y - 2.5} {x + 2.5} {y + 2.5} {{name={p} dir={d}}}")
        if x < 0 and y < 60:
            L += [f"L 4 {x} {y} -80 {y} {{}}", f"T {{{p}}} -76 {y - 6} 0 0 0.2 0.2 {{}}"]
        elif x > 0:
            L += [f"L 4 80 {y} {x} {y} {{}}", f"T {{{p}}} 76 {y - 6} 0 1 0.2 0.2 {{}}"]
        else:
            L += [f"L 4 {x} 40 {x} {y} {{}}", f"T {{{p}}} {x - 6} 36 3 0 0.2 0.2 {{}}"]
    L += ["T {@symname} -76 -58 0 0 0.25 0.25 {}", "T {@name} -76 44 0 0 0.25 0.25 {}"]
    open(os.path.join(outdir, "nfc_afe.sym"), "w").write("\n".join(L) + "\n")


# ---------------------------------------------------------------- sheet builder
class Sheet:
    def __init__(self, lib):
        self.lib, self.items, self.wires, self.inst, self.extra_pts = lib, [], [], {}, []

    def place(self, name, sym, x, y, props="", r=0, f=0):
        if sym.startswith("sky130"):
            pins = sym_pins(os.path.join(self.lib, sym))
        elif sym[:-4] in SYMS:
            pins = {p: (px, py) for p, px, py in SYMS[sym[:-4]]["pins"]}
        else:
            pins = {}
        self.inst[name] = {p: (x + rot(r, f, px, py)[0], y + rot(r, f, px, py)[1]) for p, (px, py) in pins.items()}
        self.items.append(f"C {{{sym}}} {x} {y} {r} {f} {{name={name} {props}}}")

    def P(self, inst, pin):
        return self.inst[inst][pin]

    def port(self, kind, lab, x, y, f=0):
        self.items.append(f"C {{{kind}.sym}} {x} {y} 0 {f} {{name=p_{lab} lab={lab}}}")

    def wire(self, *pts):
        pts = [tuple(map(int, p)) for p in pts]
        for a, b in zip(pts, pts[1:]):
            if a != b:
                assert a[0] == b[0] or a[1] == b[1], f"diagonal wire {a}->{b}"
                self.wires.append((a, b))

    def name(self, net, x, y):
        """Net-name label on a wire vertex (lab_wire: names the net, adds no connection)."""
        self.items.append(f"C {{lab_wire.sym}} {x} {y} 0 0 {{name=n_{net} sig_type=std_logic lab={net}}}")
        self.extra_pts.append((x, y))

    def label(self, net, x, y, f=0, r=0):
        self.items.append(f"C {{lab_pin.sym}} {x} {y} {r} {f} {{name=l{len(self.items)} sig_type=std_logic lab={net}}}")

    def supply(self, pt, net, up):
        x, y = map(int, pt)
        y2 = y - 20 if up else y + 20
        self.wire((x, y), (x, y2))
        self.label(net, x, y2, f=1)

    def text(self, s, x, y, size=0.3):
        self.items.append(f"T {{{s}}} {x} {y} 0 0 {size} {size} {{}}")

    def write(self, path):
        pts = {p for w in self.wires for p in w} | {p for i in self.inst.values() for p in i.values()} \
            | set(self.extra_pts)
        out = []
        for a, b in self.wires:                     # split at every vertex/pin lying on the wire
            on = [p for p in pts if p not in (a, b) and
                  ((a[0] == b[0] == p[0] and min(a[1], b[1]) < p[1] < max(a[1], b[1])) or
                   (a[1] == b[1] == p[1] and min(a[0], b[0]) < p[0] < max(a[0], b[0])))]
            seq = sorted([a, b] + on, key=lambda p: (p[0] - a[0]) ** 2 + (p[1] - a[1]) ** 2)
            out += list(zip(seq, seq[1:]))
        lines = HDR + self.items + [f"N {a[0]} {a[1]} {b[0]} {b[1]} {{}}" for a, b in out]
        open(path, "w").write("\n".join(lines) + "\n")


def cell(name, kind, pw="VGND=VSS VNB=VSS VPB=VDD VPWR=VDD"):
    return name, f"sky130_stdcells/{kind}.sym", f"{pw} prefix=sky130_fd_sc_hd__"


def afe(lib, outdir):
    s = Sheet(lib)
    s.text("nfc_afe - NFC analog front end (same netlist as analog/spice/nfc_afe.spice)", 0, -330, 0.5)
    s.text("clock recovery: self-biased inverter amplifier + Schmitt  ->  clk_out", 0, -270)
    s.text("missing-pulse detector: edge pulse (8 x dlybuf + XOR) resets RC timer; no carrier -> pause_out", 560, 260)
    s.text("load modulation: 4 x einvp_8 open-drain pull-down of lm_pad", 1500, 760)
    s.port("iopin", "VDD", 0, -220)
    s.port("iopin", "VSS", 0, -190)
    # clock recovery ------------------------------------------------------
    s.port("ipin", "rf_in", 0, 0)
    s.place("XCin", "nfc_cap1p.sym", 110, 0)
    n, sym, pr = cell("Xi1", "inv_1"); s.place(n, sym, 260, 0, pr)
    s.place("XRf2", "nfc_res320k.sym", 220, -90, f=1)
    s.place("XRf1", "nfc_res320k.sym", 340, -90, f=1)
    s.place("Xs1", "nfc_schmitt.sym", 460, 0)
    n, sym, pr = cell("Xb1", "clkbuf_2"); s.place(n, sym, 640, 0, pr)
    s.port("opin", "clk_out", 760, 0)
    s.wire((0, 0), s.P("XCin", "c0"))
    s.wire(s.P("XCin", "c1"), (180, 0), s.P("Xi1", "A"))                    # g1
    s.wire((180, 0), s.P("XRf2", "r1"))
    s.wire(s.P("XRf2", "r0"), s.P("XRf1", "r1"))                            # rfm
    s.wire(s.P("Xi1", "Y"), (380, 0), s.P("Xs1", "in"))                     # a1
    s.wire((380, 0), s.P("XRf1", "r0"))
    s.wire(s.P("Xs1", "out"), (540, 0), s.P("Xb1", "A"))                    # q
    s.wire(s.P("Xb1", "X"), (760, 0))
    s.name("g1", 180, 0); s.name("a1", 380, 0); s.name("q", 540, 0)
    s.name("rfm", 280, -90)
    for r in ("XRf2", "XRf1"):
        s.supply(s.P(r, "vsub"), "VSS", up=True)
    s.supply(s.P("Xs1", "VDD"), "VDD", up=True)
    s.supply(s.P("Xs1", "VSS"), "VSS", up=False)
    # delay chain + XOR -----------------------------------------------------
    s.wire((540, 0), (540, 100), (540, 180))
    prev = (540, 180)
    for i in range(1, 9):
        cx = 620 + (i - 1) * 140
        n, sym, pr = cell(f"Xd{i}", "clkdlybuf4s50_1"); s.place(n, sym, cx, 180, pr)
        s.wire(prev, s.P(f"Xd{i}", "A"))
        prev = s.P(f"Xd{i}", "X")
        if i < 8:
            s.name(f"d{i}", prev[0] + 30, 180)
    n, sym, pr = cell("Xx1", "xor2_1"); s.place(n, sym, 1760, 160, pr)
    s.wire(prev, s.P("Xx1", "B")); s.name("d8", prev[0] + 30, 180)
    s.wire((540, 100), (1680, 100), (1680, 140), s.P("Xx1", "A"))           # q to XOR
    # timer ---------------------------------------------------------------
    n, sym, pr = cell("Xdis", "einvp_8"); s.place(n, sym, 1920, 120, pr)
    s.wire(s.P("Xx1", "X"), s.P("Xdis", "TE")); s.name("pls", 1850, 160)
    s.place("XRt", "nfc_res320k.sym", 2000, 40)
    s.place("XCt", "nfc_cap1p.sym", 2040, 190, r=1)
    s.place("Xs2", "nfc_schmitt.sym", 2140, 120)
    n, sym, pr = cell("Xb2", "buf_2"); s.place(n, sym, 2260, 120, pr)
    s.port("opin", "pause_out", 2380, 120)
    s.wire(s.P("Xdis", "Z"), (2040, 120), s.P("Xs2", "in"))                 # vt
    s.wire(s.P("XRt", "r1"), (2040, 120))
    s.wire((2040, 120), s.P("XCt", "c0"))
    s.supply(s.P("XCt", "c1"), "VSS", up=False)
    s.supply(s.P("XRt", "vsub"), "VSS", up=True)
    s.wire(s.P("Xs2", "out"), s.P("Xb2", "A")); s.name("p", 2200, 120)
    s.wire(s.P("Xb2", "X"), (2380, 120))
    s.name("vt", 2040, 120)
    s.supply(s.P("Xs2", "VDD"), "VDD", up=True)
    s.supply(s.P("Xs2", "VSS"), "VSS", up=False)
    # hi net: tie cell -> discharge switch, timer resistor, 4 LM switches -----------
    n, sym, pr = cell("Xtie", "conb_1"); s.place(n, sym, 1700, 300, pr)
    s.wire(s.P("XRt", "r0"), (1860, 40), (1860, 120), (1860, 620))          # hi trunk
    s.wire((1860, 120), s.P("Xdis", "A"))
    s.wire(s.P("Xtie", "HI"), (1860, s.P("Xtie", "HI")[1]))
    s.name("hi", 1860, 40)
    lo = s.P("Xtie", "LO"); s.wire(lo, (lo[0], lo[1] + 30)); s.label("lo", lo[0], lo[1] + 30)
    for k in range(4):
        y = 320 + 100 * k
        n, sym, pr = cell(f"Xlm{k}", "einvp_8"); s.place(n, sym, 1920, y, pr)
        s.wire((1860, y), s.P(f"Xlm{k}", "A"))
        s.wire((1840, y + 40), s.P(f"Xlm{k}", "TE"))
        s.wire(s.P(f"Xlm{k}", "Z"), (2000, y))
    s.wire((1840, 360), (1840, 700), (1760, 700)); s.port("ipin", "lm_in", 1760, 700)
    s.wire((2000, 320), (2000, 700), (2080, 700)); s.port("opin", "lm_pad", 2080, 700)
    s.write(os.path.join(outdir, "nfc_afe.sch"))


def schmitt(lib, outdir):
    s = Sheet(lib)
    s.text("nfc_schmitt - std-cell Schmitt trigger: NAND4 (high threshold) / OR4 (low threshold) set-reset an SR latch",
           -40, -300, 0.35)
    s.port("iopin", "VDD", 0, -240); s.port("iopin", "VSS", 0, -210)
    s.port("ipin", "in", 0, 0)
    n, sym, pr = cell("Xn4", "nand4_1"); s.place(n, sym, 180, -100, pr)
    n, sym, pr = cell("Xo4", "or4_1"); s.place(n, sym, 180, 120, pr)
    n, sym, pr = cell("Xl1", "nand2_1"); s.place(n, sym, 420, -80, pr)
    n, sym, pr = cell("Xl2", "nand2_1"); s.place(n, sym, 420, 100, pr)
    s.wire((0, 0), (60, 0))
    s.wire((60, -160), (60, 180))
    for c in ("Xn4", "Xo4"):
        for p in "ABCD":
            x, y = s.P(c, p)
            s.wire((60, y), (x, y))
    s.wire(s.P("Xn4", "Y"), s.P("Xl1", "A")); s.name("sn", 300, -100)
    s.wire(s.P("Xo4", "X"), (280, 120), (280, 80), s.P("Xl2", "A")); s.name("rn", 280, 80)
    s.wire(s.P("Xl1", "Y"), (540, -80), (620, -80)); s.port("opin", "out", 620, -80)
    s.wire((540, -80), (540, 40), (320, 40), (320, 120), s.P("Xl2", "B"))
    s.wire(s.P("Xl2", "Y"), (560, 100), (560, -20), (340, -20), (340, -60), s.P("Xl1", "B"))
    s.name("qb", 560, 100)
    s.write(os.path.join(outdir, "nfc_schmitt.sch"))


def passive(lib, outdir, name):
    s = Sheet(lib)
    if name == "nfc_res320k":
        s.text("nfc_res320k - 320 kOhm xhigh_po poly resistor macro (w=0.35 l=57.33)", -40, -160, 0.3)
        s.place("R", "sky130_fd_pr/res_xhigh_po_0p35.sym", 200, 0, "L=57.33 model=res_xhigh_po_0p35 spiceprefix=X mult=1")
        s.port("iopin", "r1", 300, -80); s.port("iopin", "r0", 300, 80); s.port("iopin", "vsub", 120, 0, f=1)
        s.wire(s.P("R", "P"), (200, -80), (300, -80))
        s.wire(s.P("R", "M"), (200, 80), (300, 80))
        s.wire((120, 0), s.P("R", "B"))
    else:
        s.text("nfc_cap1p - 1 pF MIM capacitor macro (21 x 21 um); c1 = top plate (met4), c0 = bottom plate (met3)",
               -40, -160, 0.3)
        s.place("C", "sky130_fd_pr/cap_mim_m3_1.sym", 200, 0, "model=cap_mim_m3_1 W=21 L=21 MF=1 spiceprefix=X")
        s.port("iopin", "c1", 300, -80); s.port("iopin", "c0", 300, 80)
        s.wire(s.P("C", "c0"), (200, -80), (300, -80))      # first device terminal = top plate = c1
        s.wire(s.P("C", "c1"), (200, 80), (300, 80))
    s.write(os.path.join(outdir, name + ".sch"))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-o", "--outdir", default=".")
    ap.add_argument("--lib", default=LIB_DEFAULT, help="sky130 xschem library dir")
    a = ap.parse_args()
    os.makedirs(a.outdir, exist_ok=True)
    for n in SYMS:
        write_own_sym(a.outdir, n)
    write_afe_sym(a.outdir)
    passive(a.lib, a.outdir, "nfc_res320k")
    passive(a.lib, a.outdir, "nfc_cap1p")
    schmitt(a.lib, a.outdir)
    afe(a.lib, a.outdir)
    rc = os.path.join(a.outdir, "xschemrc")
    if not os.path.exists(rc):
        open(rc, "w").write("# Local xschemrc: sky130 setup + this folder for the project symbols\n"
                            "set PDK_ROOT [expr {[info exists env(PDK_ROOT)] ? $env(PDK_ROOT) : \"/foss/pdks\"}]\n"
                            "set PDK [expr {[info exists env(PDK)] ? $env(PDK) : \"sky130A\"}]\n"
                            "source $PDK_ROOT/$PDK/libs.tech/xschem/xschemrc\n"
                            "append XSCHEM_LIBRARY_PATH :[file dirname [file normalize [info script]]]\n")
    print("wrote nfc_afe, nfc_schmitt, nfc_res320k, nfc_cap1p (.sch + .sym) in", os.path.abspath(a.outdir))


if __name__ == "__main__":
    main()
