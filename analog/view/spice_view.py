#!/usr/bin/env python3
"""spice_view.py - draw a SPICE netlist as a circuit diagram (one SVG/PNG per .subckt).

Usage (inside the iic-osic-tools container):
    python3 spice_view.py ../spice/nfc_afe.spice              # all subcircuits
    python3 spice_view.py ../spice/nfc_afe.spice -s nfc_afe   # one subcircuit
    python3 spice_view.py ../spice/tb_afe.spice --power       # also draw supply nets
Writes diagrams/spice_<subckt>.svg / .png (and .dot) next to this script, or into -o DIR.

Pin names of sky130_fd_sc_hd cells are taken from the PDK
($PDK_ROOT/sky130A/libs.ref/sky130_fd_sc_hd/spice/sky130_fd_sc_hd.spice) when available,
otherwise from the built-in table below. Signals flow left to right: cell outputs
(X, Y, Z, Q, HI, LO, out...) drive a net (diamond), the net drives cell inputs.
Sub-circuit ports are yellow octagons, your own sub-circuits green, passives blue.
Supply nets are hidden unless --power is given.
"""
import argparse, os, re, subprocess, sys

POWER = {"vdd", "vss", "vpwr", "vgnd", "vnb", "vpb", "vsub", "gnd", "0", "vccd1", "vssd1", "vdpwr"}
OUT_PINS = {"x", "y", "z", "q", "qn", "hi", "lo", "out"}

# Fallback pin orders (same order as the sky130 SPICE libraries)
BUILTIN = {
    "sky130_fd_sc_hd__inv_1": "A VGND VNB VPB VPWR Y",
    "sky130_fd_sc_hd__nand2_1": "A B VGND VNB VPB VPWR Y",
    "sky130_fd_sc_hd__nand4_1": "A B C D VGND VNB VPB VPWR Y",
    "sky130_fd_sc_hd__or4_1": "A B C D VGND VNB VPB VPWR X",
    "sky130_fd_sc_hd__xor2_1": "A B VGND VNB VPB VPWR X",
    "sky130_fd_sc_hd__clkbuf_2": "A VGND VNB VPB VPWR X",
    "sky130_fd_sc_hd__buf_2": "A VGND VNB VPB VPWR X",
    "sky130_fd_sc_hd__clkdlybuf4s50_1": "A VGND VNB VPB VPWR X",
    "sky130_fd_sc_hd__einvp_8": "A TE VGND VNB VPB VPWR Z",
    "sky130_fd_sc_hd__conb_1": "VGND VNB VPB VPWR HI LO",
    "sky130_fd_pr__res_xhigh_po_0p35": "R0 R1 B",
    "sky130_fd_pr__cap_mim_m3_1": "C1 C0",
    "sky130_fd_pr__nfet_01v8": "D G S B",
    "sky130_fd_pr__pfet_01v8": "D G S B",
}
PASSIVE_PREFIX = ("sky130_fd_pr__res", "sky130_fd_pr__cap")


def read_lines(path):
    """Logical lines: strip comments, join '+' continuations."""
    out = []
    for raw in open(path, errors="replace"):
        s = raw.split("$")[0].rstrip("\n")
        if s.lstrip().startswith("*") or not s.strip():
            continue
        if s.lstrip().startswith("+") and out:
            out[-1] += " " + s.lstrip()[1:]
        else:
            out.append(s.strip())
    return out


def parse(path, keep_empty=False):
    """Return {subckt_name: {'pins': [...], 'inst': [(name, kind, nets, params)]}}"""
    subs, cur, ctrl = {}, None, False
    for ln in read_lines(path):
        low = ln.lower()
        if low.startswith(".control"):
            ctrl = True; continue
        if low.startswith(".endc"):
            ctrl = False; continue
        if ctrl:
            continue
        tok = ln.split()
        if low.startswith(".subckt"):
            cur = tok[1]
            subs[cur] = {"pins": [t for t in tok[2:] if "=" not in t], "inst": []}
            continue
        if low.startswith(".ends"):
            cur = None; continue
        if low.startswith("."):
            continue
        key = cur or "top"
        subs.setdefault(key, {"pins": [], "inst": []})
        name, c = tok[0], tok[0][0].lower()
        params = " ".join(t for t in tok if "=" in t)
        plain = [t for t in tok[1:] if "=" not in t]
        if c == "x":
            kind, nets = plain[-1], plain[:-1]
        elif c in "rclvi":
            nets = plain[:2]
            kind = c.upper() + ((" " + " ".join(plain[2:])) if plain[2:] else "")
        elif c == "m":
            nets, kind = plain[:4], (plain[4] if len(plain) > 4 else "M")
        else:
            continue
        subs[key]["inst"].append((name, kind, nets, params))
    return {k: v for k, v in subs.items() if v["inst"] or keep_empty}


def pdk_pins():
    tab = {k: v.split() for k, v in BUILTIN.items()}
    root = os.environ.get("PDK_ROOT")
    if root:
        f = os.path.join(root, "sky130A/libs.ref/sky130_fd_sc_hd/spice/sky130_fd_sc_hd.spice")
        if os.path.exists(f):
            for ln in read_lines(f):
                t = ln.split()
                if t[0].lower() == ".subckt":
                    tab[t[1]] = [p for p in t[2:] if "=" not in p]
    return tab


def inst_pins(kind, nets, subs, pintab):
    pins = subs[kind]["pins"] if kind in subs else (pintab.get(kind) or pintab.get(kind.lower()) or [])
    return (list(pins) + [f"p{i+1}" for i in range(len(pins), len(nets))])[:len(nets)]


def out_ports(kind, subs, pintab, depth=0):
    """Ports of a user sub-circuit that are driven by a cell output inside it."""
    if kind not in subs or depth > 6:
        return set()
    driven = set()
    for _, k, nets, _ in subs[kind]["inst"]:
        outs = out_ports(k, subs, pintab, depth + 1)
        for p, n in zip(inst_pins(k, nets, subs, pintab), nets):
            if p.lower() in OUT_PINS or p in outs:
                driven.add(n)
    return {p for p in subs[kind]["pins"] if p in driven}


def is_passive(kind, subs, depth=0):
    """Primitive R/C/L/sources, sky130 res/cap devices, or a sub-circuit made only of those."""
    if kind.startswith(PASSIVE_PREFIX) or kind.split()[0] in ("R", "C", "L", "V", "I"):
        return True
    if kind in subs and depth < 3 and subs[kind]["inst"]:
        return all(is_passive(k, subs, depth + 1) for _, k, _, _ in subs[kind]["inst"])
    return False


def included(path, seen=None):
    """Sub-circuits from .include/.lib files next to the netlist (pin names only; files < 1 MB)."""
    seen = seen or set()
    found = {}
    base = os.path.dirname(os.path.abspath(path))
    for ln in read_lines(path):
        t = ln.split()
        if t[0].lower() in (".include", ".inc", ".lib") and len(t) > 1:
            f = os.path.join(base, os.path.expandvars(t[1].strip("'\"")))
            if f in seen or not os.path.isfile(f) or os.path.getsize(f) > 1_000_000:
                continue
            seen.add(f)
            found.update(parse(f, keep_empty=True))
            found.update(included(f, seen))
    return found


def q(s):
    return '"' + s.replace('"', "'") + '"'


def esc(s):
    return re.sub(r"([{}|<>\"])", r"\\\1", s)


def to_dot(name, sub, subs, pintab, show_power):
    L = [f"digraph {q(name)} {{", "rankdir=LR; nodesep=0.25; ranksep=0.6;",
         f"label={q(name + '  (drawn from SPICE)')}; labelloc=t; fontsize=20;",
         "node [fontname=Helvetica, fontsize=10]; edge [arrowsize=0.6];"]
    hide = set() if show_power else POWER
    ports = [p for p in sub["pins"] if p.lower() not in hide]
    for p in ports:
        L.append(f"{q('net_' + p)} [label={q(p)}, shape=octagon, style=filled, fillcolor=\"#ffe9a8\"];")
    nets = set()
    for (iname, kind, inets, params) in sub["inst"]:
        user = kind in subs
        pins = inst_pins(kind, inets, subs, pintab)
        oset = {p.lower() for p in out_ports(kind, subs, pintab)} | OUT_PINS
        conn = [(p, n) for p, n in zip(pins, inets) if n.lower() not in hide and p.lower() not in hide]
        passive = is_passive(kind, subs)
        short = kind.replace("sky130_fd_sc_hd__", "").replace("sky130_fd_pr__", "")
        lbl = esc(iname) + "\\n" + esc(short) + (("\\n" + esc(params)) if params and not user else "")
        for _, n in conn:
            nets.add(n)
        if passive or not conn:
            fill = "#d8ecff" if passive else "#eeeeee"
            L.append(f"{q('i_' + iname)} [shape=box, style=\"rounded,filled\", fillcolor=\"{fill}\", label=\"{lbl}\"];")
            for p, n in conn:
                L.append(f"{q('net_' + n)} -> {q('i_' + iname)} [dir=none, headlabel={q(p)}, fontsize=8];")
            continue
        ins = [p for p, _ in conn if p.lower() not in oset]
        outs = [p for p, _ in conn if p.lower() in oset]
        fill = "#e3f5e1" if user else "#ffffff"
        left = "|".join(f"<{p}> {esc(p)}" for p in ins) or " "
        right = "|".join(f"<{p}> {esc(p)}" for p in outs) or " "
        L.append(f"{q('i_' + iname)} [shape=record, style=filled, fillcolor=\"{fill}\", "
                 f"label=\"{{{{{left}}}|{lbl}|{{{right}}}}}\"];")
        for p, n in conn:
            if p.lower() in oset:
                L.append(f"{q('i_' + iname)}:{q(p)}:e -> {q('net_' + n)};")
            else:
                L.append(f"{q('net_' + n)} -> {q('i_' + iname)}:{q(p)}:w;")
    for n in sorted(nets - set(ports)):
        L.append(f"{q('net_' + n)} [label={q(n)}, shape=diamond, fontsize=9, width=0.3, height=0.3];")
    L.append("}")
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("netlist")
    ap.add_argument("-s", "--subckt", help="only this subcircuit")
    ap.add_argument("-o", "--outdir", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "diagrams"))
    ap.add_argument("--power", action="store_true", help="draw supply nets too")
    ap.add_argument("--png-dpi", type=int, default=110)
    a = ap.parse_args()
    subs = parse(a.netlist)
    names = [a.subckt] if a.subckt else list(subs)
    for k, v in included(a.netlist).items():
        subs.setdefault(k, v)
    pintab = pdk_pins()
    os.makedirs(a.outdir, exist_ok=True)
    for n in names:
        if n not in subs:
            sys.exit(f"subckt {n} not found; have: {', '.join(subs)}")
        base = os.path.join(a.outdir, "spice_" + n)
        with open(base + ".dot", "w") as f:
            f.write(to_dot(n, subs[n], subs, pintab, a.power))
        for fmt, extra in (("svg", []), ("png", [f"-Gdpi={a.png_dpi}"])):
            subprocess.run(["dot", "-T" + fmt, *extra, base + ".dot", "-o", base + "." + fmt], check=True)
        print(f"{n:28s} {len(subs[n]['inst']):3d} instances -> {base}.svg")


if __name__ == "__main__":
    main()
