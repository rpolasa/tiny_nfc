"""Resistance network of the macro-internal VDD / VSS routes (from the routed DEF), to see how much
supply route the clk_out / pause_out drivers share with the analog devices.
- wires: DEF segments, default widths met1/met2 0.14 um, met3 0.30 um; sheet R met1/met2 0.125, met3 0.047 ohm/sq
- vias: M1M2 4.5 ohm, M2M3 3.4 ohm per cut (DEF via = 1 cut); device-internal li/mcon not modelled
- device pins: met1 pin rects from the device-cell LEFs; a route point inside a pin rect joins that pin
- the met3 edge strap (macro pin) is the reference node (ideal: the top-level PDN lands on it)
Prints each block's R to the strap and the transfer R from the output drivers' supply pins to the
analog blocks' supply pins (V at the victim per A drawn by the driver).  Usage: python3 supply_r.py"""
import re, os, sys, numpy as np, json
from collections import defaultdict
HERE = os.path.dirname(os.path.abspath(__file__))
W = f"{HERE}/work"
DEF = open(f"{W}/nfc_afe_ana.def").read()
DBU = 1000.0
RS = {"met1": 0.125, "met2": 0.125, "met3": 0.047}
WD = {"met1": 0.14, "met2": 0.14, "met3": 0.30}
RV = {"M1M2_PR": ("met1", "met2", 4.5), "M1M2_PR_MR": ("met1", "met2", 4.5), "M2M3_PR": ("met2", "met3", 3.4)}

# cell pin rects
pins = {}
for f in os.listdir(f"{W}/cells"):
    if not f.endswith(".lef"): continue
    t = open(f"{W}/cells/{f}").read()
    org = [float(x) for x in re.search(r"ORIGIN (\S+) (\S+)", t).groups()]
    for m in re.finditer(r"PIN (\w+)(.*?)END \1", t, re.S):
        rs = []
        for lm in re.finditer(r"LAYER (\w+) ;(.*?)(?=LAYER|END)", m.group(2), re.S):
            for r in re.finditer(r"RECT (\S+) (\S+) (\S+) (\S+)", lm.group(2)):
                x1, y1, x2, y2 = map(float, r.groups())
                rs.append((lm.group(1), x1 + org[0], y1 + org[1], x2 + org[0], y2 + org[1]))
        pins[(f[:-4], m.group(1))] = rs
comp = {m.group(1): (m.group(2), float(m.group(3)) / DBU, float(m.group(4)) / DBU)
        for m in re.finditer(r"- (\S+) (\S+) \+ FIXED \( (\S+) (\S+) \) N", DEF)}
strap = {"VDD": ("met3", 0, 121.7, 88, 124.7), "VSS": ("met3", 0, 0, 88, 3.0)}

NDRW = {m.group(1): float(m.group(2)) / DBU for m in re.finditer(r"\+ LAYER (\w+) WIDTH (\d+)", DEF)}
def subnets(net):
    """routing nets that make up VDD / VSS (split per domain: VDD_A, VDD_D, ...)"""
    sec = DEF[DEF.find("\nNETS"):]
    found = re.findall(r"\n\s*- (" + net + r"(?:_[A-Z])?) \(", sec)
    return sorted(set(found)) or [net]
def net_graph(net):
    sec = DEF[DEF.find("\nNETS"):]
    body = re.search(r"\n\s*- " + net + r" (.*?);\s*\n", sec, re.S).group(1)
    global WD
    WD = ({k: NDRW[k] for k in ("met1", "met2", "met3")} if "NONDEFAULTRULE" in body else {"met1": 0.14, "met2": 0.14, "met3": 0.30})
    conns = re.findall(r"\( (\S+) (\S+) \)", body.split("+ ROUTED")[0])
    rt = "ROUTED" + body.split("+ ROUTED")[1]
    segs, vias = [], []
    for st in re.split(r"\s(?:ROUTED|NEW)\s", " " + rt.replace("ROUTED", " ROUTED ", 1))[1:]:
        lay = st.split()[0]
        pts = []; last = None
        for m in re.finditer(r"\(\s*(\S+)\s+(\S+)(?:\s+\S+)?\s*\)", st):
            x = last[0] if m.group(1) == "*" else float(m.group(1)) / DBU
            y = last[1] if m.group(2) == "*" else float(m.group(2)) / DBU
            last = (x, y); pts.append(last)
        tail = st.strip().split()[-1]
        if len(pts) >= 2: segs.append((lay, pts[0], pts[1], WD[lay] if lay in WD else 0.14))
        if tail in RV: vias.append((tail, pts[-1]))
    return conns, segs, vias

def build(net):
    conns, segs, vias = [], [], []
    for sn in subnets(net):
        c, sg, v = net_graph(sn)
        # keep sub-nets apart (prefix the layer) so only the strap joins them
        conns += c; segs += [(sn + ":" + l, a, b, w) for (l, a, b, w) in sg]; vias += [(sn, vv, p) for (vv, p) in v]
    nodes = {}; edges = []
    def nid(k):
        if k not in nodes: nodes[k] = len(nodes)
        return nodes[k]
    # split segments at every route point lying on them (T-junctions)
    pts_by_layer = defaultdict(set)
    for lay, a, b, w in segs: pts_by_layer[lay] |= {a, b}
    for sn, v, p in vias:
        l1, l2, _ = RV[v]; pts_by_layer[sn + ":" + l1].add(p); pts_by_layer[sn + ":" + l2].add(p)
    for lay, a, b, w in segs:
        on = [p for p in pts_by_layer[lay] if min(a[0], b[0]) - 1e-6 <= p[0] <= max(a[0], b[0]) + 1e-6
              and min(a[1], b[1]) - 1e-6 <= p[1] <= max(a[1], b[1]) + 1e-6]
        on.sort(key=lambda p: abs(p[0] - a[0]) + abs(p[1] - a[1]))
        for p, q in zip(on, on[1:]):
            L = abs(p[0] - q[0]) + abs(p[1] - q[1])
            if L > 0: edges.append((nid((lay, p)), nid((lay, q)), RS[lay.split(":")[1]] * max(L, 0.01) / w))
    for sn, v, p in vias:
        l1, l2, r = RV[v]; edges.append((nid((sn + ":" + l1, p)), nid((sn + ":" + l2, p)), r))
    # pins
    pinnode = {}
    allpts = [(k, i) for k, i in nodes.items()]
    for inst, pn in conns:
        if inst == "PIN": continue
        cell, x0, y0 = comp[inst]
        rects = [(l, x0 + a, y0 + b, x0 + c, y0 + d) for (l, a, b, c, d) in pins.get((cell, pn), [])]
        n = nid(("pin", inst, pn)); pinnode[(inst, pn)] = n
        hit = False
        for (lay, p), i in allpts:
            for (l, a, b, c, d) in rects:
                if l == lay.split(":")[-1] and a - 1e-3 <= p[0] <= c + 1e-3 and b - 1e-3 <= p[1] <= d + 1e-3:
                    edges.append((n, i, 0.05)); hit = True
        if not hit: pinnode[(inst, pn)] = None
    # the met3 edge strap as a resistive bar (1 um sections, 3 um wide); the top-level PDN met4 stripes land on
    # it with via3 arrays at local x 2.76-6.06 and 82.76-86.06 (flow/pdn_cfg.tcl) -> those sections are the reference
    s = nid(("strap",))
    l, a, b, c, d = strap[net]
    sec = [nid(("strapx", k)) for k in range(int(c - a) + 1)]
    for k in range(len(sec) - 1): edges.append((sec[k], sec[k + 1], RS["met3"] * 1.0 / (d - b)))
    for k in range(len(sec)):
        if 2.76 <= a + k <= 6.06 or 82.76 <= a + k <= 86.06: edges.append((sec[k], s, 0.02))
    for (lay, p), i in allpts:
        if lay.split(":")[-1] == l and a <= p[0] <= c and b <= p[1] <= d:
            edges.append((i, sec[min(len(sec) - 1, int(round(p[0] - a)))], 0.01))
    return nodes, edges, pinnode, s

def solve(nodes, edges, s):
    n = len(nodes); G = np.zeros((n, n))
    for i, j, r in edges:
        g = 1 / r; G[i, i] += g; G[j, j] += g; G[i, j] -= g; G[j, i] -= g
    keep = [k for k in range(n) if k != s]
    # isolated nodes -> tiny leak to keep G invertible
    Gk = G[np.ix_(keep, keep)] + np.eye(len(keep)) * 1e-9
    Z = np.linalg.inv(Gk)
    idx = {k: m for m, k in enumerate(keep)}
    return Z, idx

GROUPS = {  # schematic block -> instance-name prefixes (DEF names)
    "clk_out drv Xi2": ["Xi2_"], "ck drv Xi1": ["Xi1_"], "pause drv Xi3": ["Xi3_"],
    "clk Schmitt Xs1": ["Xs1_"], "pause Schmitt Xs2": ["Xs2_"],
    "preamp1 Xp1": ["Xp1_"], "preamp2 Xp2": ["Xp2_"], "hyst comp Xh": ["Xh_"], "OTA Xc": ["Xc1", "Xc2", "Xc3", "Xc4", "Xct"],
    "bias Xb/XRb": ["Xb1", "Xb2", "Xb3", "Xb4", "XRb", "Xs1 ", "Xs2 ", "Xs3"], "vcm divider XRv": ["XRv"], "timer XRt/XCt": ["XRt", "XCt", "Xdis"],
    "test mux / buffer": ["Xm", "Xbuf", "Xob", "Xoy"],
}
AGG = ["clk_out drv Xi2", "ck drv Xi1", "clk Schmitt Xs1"]
def grp(inst):
    for g, ps in GROUPS.items():
        for p in ps:
            if (inst + " ").startswith(p): return g
    return None

if __name__ == "__main__":
    out = {}
    for net in ("VDD", "VSS"):
        nodes, edges, pinnode, s = build(net)
        Z, idx = solve(nodes, edges, s)
        miss = [k for k, v in pinnode.items() if v is None]
        # supply-current pins only (source / drain / resistor end), not bulk taps
        cur = {k: v for k, v in pinnode.items() if v is not None and k[1] in ("s", "d", "r1", "r2", "c1", "c2")}
        bygrp = defaultdict(list)
        for (inst, pn), v in cur.items():
            g = grp(inst)
            if g: bygrp[g].append(idx[v])
        print(f"\n== {net}: {len(nodes)} nodes, {len(edges)} edges, {len(pinnode)} pin conns, {len(miss)} unmatched {miss[:6]}")
        print(f"{'block':22s} R_to_strap(ohm) " + " ".join(f"Zt<-{a.split()[-1]:>4s}" for a in AGG))
        res = {}
        for g, ii in bygrp.items():
            r = float(np.mean([Z[i, i] for i in ii]))
            zt = []
            for a in AGG:
                jj = bygrp.get(a, [])
                zt.append(float(np.mean([Z[i, j] for i in ii for j in jj])) if jj else float("nan"))
            res[g] = dict(R=r, Zt=dict(zip(AGG, zt)))
            print(f"{g:22s} {r:10.1f}      " + " ".join(f"{z:9.1f}" for z in zt))
        out[net] = res
    json.dump(out, open(f"{HERE}/supply_r.json", "w"), indent=1)
