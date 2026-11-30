"""Placement + OpenROAD routing script generation for nfc_afe_ana."""
import json, re, sys, os
HERE = os.path.dirname(os.path.abspath(__file__))
J = json.load(open(f"{HERE}/devs.json"))
geo, devs = J["geo"], J["devs"]
W = 88.0                     # macro width (two top-level PDN stripe pairs fall in the side zones)
XMIN, XMAX = 1.0, 87.0       # device area
CXMIN, CXMAX = 8.0, 80.0     # MIM caps only here: side zones 0..8 / 80..88 keep met4 free for the PDN stripes
SH, GX, GY, GS = 26.8, 1.0, 1.0, 2.5
STRAP = 3.0
def san(n): return n.replace(".", "_")
def size(k):
    b = geo[k]["bbox"]; return b[2] - b[0], b[3] - b[1]

import sys as _sys
_sys.path.insert(0, "/home/claude/rev2/mac/v4")
from arrays import ARRAYS, full_rows
DEV = {d["inst"]: d for d in devs}
def item_dims(it):
    if it[0] == "dev":
        return size(DEV[it[1]]["key"])
    rows = full_rows(it[1]); ws, hs = [], []
    for r in rows:
        sz = [size(DEV[n]["key"]) for n in r]
        ws.append(sum(w for w, h in sz) + GX * (len(r) - 1)); hs.append(max(h for w, h in sz))
    return max(ws), sum(hs) + GY * (len(rows) - 1)
def place_item(it, x, y, pl):
    if it[0] == "dev":
        pl[it[1]] = (round(x, 2), round(y, 2)); return
    rows = full_rows(it[1]); W0, _ = item_dims(it); yy = y
    for r in rows:
        sz = [size(DEV[n]["key"]) for n in r]; rw = sum(w for w, h in sz) + GX * (len(r) - 1)
        xx = x + (W0 - rw) / 2
        for n, (w, h) in zip(r, sz):
            pl[n] = (round(xx, 2), round(yy, 2)); xx += w + GX
        yy += max(h for w, h in sz) + GY
def is_cap(it): return it[0] == "dev" and DEV[it[1]]["kind"] == "cap"
def pack(items):
    pl = {}
    shelf_y = STRAP + 2.0
    x = XMIN; col = []; colw = 0; coly = 0
    for it in items:
        w, h = item_dims(it)
        if col and is_cap(it) == is_cap(col[0]) and coly + GY + h <= SH and (w <= colw + 0.5 or x + max(w, colw) <= XMAX):
            y = coly + GY; colw = max(colw, w)
        else:
            x = x + colw + GX if col else x
            col, colw, y = [], w, 0.0
            if is_cap(it) and x < CXMIN:
                x = CXMIN
            if x + w > (CXMAX if is_cap(it) else XMAX):
                shelf_y += SH + GS; x = CXMIN if is_cap(it) else XMIN
        col.append(it); coly = y + h
        place_item(it, x, shelf_y + y, pl)
    return pl, shelf_y + SH
inarr = {n for a in ARRAYS for r in full_rows(a) for n in r}
def D(*names): return [("dev", n) for n in names]
def A(*names): return [("arr", n) for n in names]
def pre(p): return [("dev", d["inst"]) for d in devs if d["inst"].startswith(p) and d["inst"] not in inarr]
pl = {}
def row(y, cols, x=XMIN):
    """cols = list of columns; a column = list of items stacked bottom-up; returns the row top"""
    top = y
    for col in cols:
        cw = max(item_dims(it)[0] for it in col); yy = y
        for it in col:
            w, h = item_dims(it)
            if is_cap(it): assert CXMIN - 1e-6 <= x and x + w <= CXMAX + 1e-6, (it, x, w)
            place_item(it, x + (cw - w) / 2, yy, pl); yy += h + GY
        top = max(top, yy - GY); x += cw + GX
    assert x - GX <= W - 0.3, (cols, x)
    return top
def tg(k): return [D(f"Xm{k}.Xi", f"Xm{k}.Xn"), D(f"Xm{k}.Xj", f"Xm{k}.Xp")]
y = STRAP + 2.0
# row 1: bias (3x3 common-centroid NMOS array, PMOS pair, start-up), input R, coupling cap over rf_in, output TGs over tm_out
y = row(y, [A("bn", "bp"), D("XRb", "Xs2", "Xs3"), D("XRina"), D("XRinb"), D("XCin"),
            D("Xob.Xp", "Xob.Xn", "Xob.Xi", "Xob.Xj"), D("Xoy.Xp", "Xoy.Xn", "Xoy.Xi", "Xoy.Xj"), D("Xi3.Xn", "Xi3.Xp")]) + GS
# row 2: vcm divider + MOS cap next to preamp 1 (directly above the coupling cap), its loads, buffer enables
y = row(y, [D("XRv1a"), D("XRv1b"), D("XRv1c"), D("XRv2a"), D("XRv2b"), D("XRv2c"), D("Xcv"), A("tp1", "p1"),
            D("Xp1.XL1", "Xp1.XL2"), D("Xbuf.Xi", "Xbuf.Xns"), D("Xbuf.Xj", "Xbuf.Xps"), D("Xm4.Xi", "Xm4.Xn"), D("Xm4.Xj", "Xm4.Xp"), D("Xm2.Xj", "Xm2.Xp", "Xm6.Xj")]) + GS
# row 3: OTA | comparator | comparator loads | preamp 2 (above preamp 1) | preamp-2 loads
y = row(y, [A("tot", "oti", "otl"), A("thc", "hc") + D("Xs1"), D("Xh.XL1", "Xh.XL2"), A("tp2", "p2"), D("Xp2.XL1", "Xp2.XL2"), D("Xm1.Xi", "Xm1.Xn")]) + GS
# row 4: clock Schmitt + drivers above the OTA, edge differentiators, timer cap
y = row(y, [D("Xs1.Xn1", "Xs1.Xn2", "Xs1.Xn3", "Xi1.Xn"), D("Xs1.Xp1", "Xs1.Xp2", "Xs1.Xp3"), D("Xi1.Xp", "Xi2.Xn", "Xi2.Xp"),
            D("XCd"), D("XRx"), D("Xdis", "Xdis2"), D("XCd2"), D("XRx2", "Xm6.Xn", "Xm6.Xp"), D("XCt"), D("Xm5.Xn", "Xm5.Xp", "Xm5.Xi", "Xm5.Xj"), D("Xm1.Xj", "Xm1.Xp")]) + GS
# row 5: timer resistor + pause Schmitt (above the timer cap's left end), test-mux gates in two tiers (under the control pins), buffer N tail
def tg2(k1, k2): return [D(f"Xm{k1}.Xi", f"Xm{k1}.Xn", f"Xm{k2}.Xi", f"Xm{k2}.Xn"), D(f"Xm{k1}.Xj", f"Xm{k1}.Xp", f"Xm{k2}.Xj", f"Xm{k2}.Xp")]
top = row(y, [D("XRta"), D("XRtb"), D("Xs2.Xn1", "Xs2.Xn2", "Xs2.Xn3"), D("Xs2.Xp1", "Xs2.Xp2", "Xs2.Xp3")]
           + [D("Xm2.Xi", "Xm2.Xn", "Xm6.Xi")] + tg2(3, 7) + [A("bnt", "bpt", "bp34"), A("bn12", "bn34", "bp12")])
# row 6: buffer P tail, input pairs and mirrors

seen = set(pl); missing = [d["inst"] for d in devs if d["inst"] not in seen]
assert not missing, missing
H = round(top + 2.0 + STRAP, 2)
print(f"macro {W} x {H}  ({len(pl)} devices)")

# ---- supply domains for routing: the switching blocks (Schmitts, clk/pause drivers, edge differentiators,
# test mux + buffer) get their own VDD/VSS trees to the edge straps, so their supply current never flows in
# the analog blocks' supply wires (star at the strap).  Both trees are wide (NDR) and merge into the single
# VDD / VSS strap pins when the layout is written (mag.tcl), so the macro still has one VDD and one VSS.
DOM_D = ("Xs1.", "Xs2.", "Xi1.", "Xi2.", "Xi3.", "XRx", "XCd", "Xbuf.", "Xm", "Xob.", "Xoy.")
def dom(inst): return "D" if inst.startswith(DOM_D) else "A"
def dnet(inst, n): return f"{n}_{dom(inst)}" if n in ("VDD", "VSS") else n
PWR_NETS = ["VDD_A", "VDD_D", "VSS_A", "VSS_D"]
# strap pin segments (x0, x1) used for routing; gaps carry met3 obstructions (the full strap is painted later)
STRAP_PINS = {"VDD_A": [(0.0, 19.5)], "VDD_D": [(62.0, 88.0)], "VSS_A": [(0.0, 47.2)], "VSS_D": [(48.7, 66.5)]}   # DRT: one BPin per BTerm

# ---- structural verilog
pins_of = {"mos": ("d", "g", "s", "b"), "res": ("r1", "r2", "b"), "cap": ("c1", "c2")}
ports = ["rf_in", "clk_out", "pause_out", "tm_out", "tm_ext"] + [f"tm_s{k}" for k in range(1, 8)] + ["tm_buf", "tm_byp"] + PWR_NETS
nets = set()
v = [f"module nfc_afe_ana ({', '.join(ports)});"] + [f"  inout {p};" for p in ports]
body = []
for d in devs:
    conn = ", ".join(f".{p}({dnet(d['inst'], san(d[p]))})" for p in pins_of[d["kind"]])
    nets.update(dnet(d["inst"], san(d[p])) for p in pins_of[d["kind"]])
    body.append(f"  {geo[d['key']]['cell']} {san(d['inst'])} ({conn});")
v += [f"  wire {n};" for n in sorted(nets - set(ports))] + body + ["endmodule"]
open(f"{HERE}/nfc_afe_ana_dev.v", "w").write("\n".join(v) + "\n")

# ---- OpenROAD script
P = os.environ.get("PDK_ROOT", "/home/claude/pdk") + "/sky130A/libs.ref/sky130_fd_sc_hd"
t = [f"read_lef {P}/techlef/sky130_fd_sc_hd__nom.tlef", f"read_lef {P}/lef/sky130_fd_sc_hd.lef"]
t += [f"read_lef {HERE}/cells/{geo[k]['cell']}.lef" for k in sorted(geo)]
t += [f"read_verilog {HERE}/nfc_afe_ana_dev.v", "link_design nfc_afe_ana",
      f'initialize_floorplan -die_area "0 0 {W} {H}" -core_area "0 0 {W} {H}" -site unithd',
      "remove_rows" if False else "", "make_tracks",
      "set block [ord::get_db_block]", "set tech [ord::get_db_tech]"]
for d in devs:
    b = geo[d["key"]]["bbox"]; x, y = pl[d["inst"]]
    # place_inst location = lower-left of the cell boundary
    t.append(f"place_inst -name {san(d['inst'])} -location {{{x} {y}}} -orient R0 -status FIRM")
def bpin(name, layer, x0, y0, x1, y1):
    return [f"set bt [$block findBTerm {name}]", "set bp [odb::dbBPin_create $bt]",
            f"odb::dbBox_create $bp [$tech findLayer {layer}] [expr int({x0}*1000)] [expr int({y0}*1000)] [expr int({x1}*1000)] [expr int({y1}*1000)]",
            "$bp setPlacementStatus FIRM"]
for n, segs in STRAP_PINS.items():
    for x0, x1 in segs:
        y0, y1 = (0, STRAP) if n.startswith("VSS") else (H - STRAP, H)
        t += bpin(n, "met3", x0, y0, x1, y1)
def gaps(segs):
    edges = sorted(segs); g = []; x = 0.0
    for a, b in edges:
        if a > x: g.append((x, a))
        x = max(x, b)
    if x < W: g.append((x, W))
    return g
for rail, (y0, y1) in (("VSS", (0, STRAP)), ("VDD", (H - STRAP, H))):
    segs = [sg for n, ss in STRAP_PINS.items() if n.startswith(rail) for sg in ss]
    for a, b in gaps(segs):
        t.append(f"odb::dbObstruction_create $block [$tech findLayer met3] [expr int({a}*1000)] [expr int({y0}*1000)] [expr int({b}*1000)] [expr int({y1}*1000)]")
# analog pins at the bottom (straight down to ua[0] / ua[1] when the macro sits at die x = 85)
t += bpin("rf_in", "met2", 67.0, 0, 67.5, 1.0) + bpin("tm_out", "met2", 47.7, 0, 48.2, 1.0)
top_pins = ["tm_ext", "clk_out", "pause_out", "tm_buf", "tm_byp"] + [f"tm_s{k}" for k in range(1, 8)]
for i, p in enumerate(top_pins):
    x = 20.0 + 3.68 * i
    t += bpin(p, "met2", x, H - 1.0, x + 0.5, H)
# capm.11 keep-out: met3 obstructions around every MIM cap
for d in devs:
    for r in geo[d["key"]]["keepout"]:
        b = geo[d["key"]]["bbox"]; x, y = pl[d["inst"]]
        ox, oy = x - b[0], y - b[1]
        t.append(f"odb::dbObstruction_create $block [$tech findLayer met3] [expr int({r[0]+ox:.3f}*1000)] [expr int({r[1]+oy:.3f}*1000)] [expr int({r[2]+ox:.3f}*1000)] [expr int({r[3]+oy:.3f}*1000)]")
NDR_W = os.environ.get("NDR_W", "*3")   # multiple of the default width on every layer (layer:value lists parse unreliably)
t += [f"create_ndr -name PWR -spacing {{*1}} -width {{{NDR_W}}}"]
t += [f"assign_ndr -ndr PWR -net {n}" for n in PWR_NETS]
t += ["set_routing_layers -signal met1-met3",
      "global_route -allow_congestion -verbose",
      "detailed_route -output_drc route_drc.rpt -droute_end_iter 64 -verbose 1",
      f"write_def {HERE}/nfc_afe_ana.def", "exit"]
open(f"{HERE}/route.tcl", "w").write("\n".join(t) + "\n")
json.dump(dict(W=W, H=H, pl=pl, strap_pins=STRAP_PINS), open(f"{HERE}/place.json", "w"), indent=1)
