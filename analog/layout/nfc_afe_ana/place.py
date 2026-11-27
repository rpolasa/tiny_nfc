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

def pack(order):
    pl = {}
    shelf_y = STRAP + 2.0
    x = XMIN; col = []; colw = 0; coly = 0
    for d in order:
        w, h = size(d["key"])
        if col and (d["kind"] == "cap") == (col[0]["kind"] == "cap") and coly + GY + h <= SH and (w <= colw + 0.5 or x + max(w, colw) <= XMAX):
            y = coly + GY; colw = max(colw, w)
        else:
            x = x + colw + GX if col else x
            col, colw, y = [], w, 0.0
            if d["kind"] == "cap" and x < CXMIN:
                x = CXMIN
            if x + w > (CXMAX if d["kind"] == "cap" else XMAX):
                shelf_y += SH + GS; x = CXMIN if d["kind"] == "cap" else XMIN
        col.append(d); coly = y + h
        pl[d["inst"]] = (round(x, 2), round(shelf_y + y, 2))
    return pl, shelf_y + SH

groups = ['Xh.', 'Xdis', 'Xc3', 'XRx', 'Xoy.', 'XCin', 'Xct', 'Xp1.', 'XRin', 'Xcv', 'Xi1.', 'Xs3', 'Xm', 'XRb', 'Xi2.', 'Xb', 'XCt', 'XRt', 'Xi3.', 'Xp2.', 'XRv', 'Xc1', 'Xbuf.', 'Xs1', 'Xob.', 'XCd', 'Xc2', 'Xc4', 'Xs2']
order, seen = [], set()
for g in groups:
    for d in devs:
        if d["inst"].startswith(g) and d["inst"] not in seen:
            order.append(d); seen.add(d["inst"])
order += [d for d in devs if d["inst"] not in seen]
pl, top = pack(order)
H = round(top + 2.0 + STRAP, 2)
print(f"macro {W} x {H}  ({len(pl)} devices)")

# ---- structural verilog
pins_of = {"mos": ("d", "g", "s", "b"), "res": ("r1", "r2", "b"), "cap": ("c1", "c2")}
ports = ["rf_in", "clk_out", "pause_out", "tm_out", "tm_ext"] + [f"tm_s{k}" for k in range(1, 8)] + ["tm_buf", "tm_byp", "VDD", "VSS"]
nets = set()
v = [f"module nfc_afe_ana ({', '.join(ports)});"] + [f"  inout {p};" for p in ports]
body = []
for d in devs:
    conn = ", ".join(f".{p}({san(d[p])})" for p in pins_of[d["kind"]])
    nets.update(san(d[p]) for p in pins_of[d["kind"]])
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
t += bpin("VSS", "met3", 0, 0, W, STRAP) + bpin("VDD", "met3", 0, H - STRAP, W, H)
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
t += ["set_routing_layers -signal met1-met3",
      "global_route -allow_congestion -verbose",
      "detailed_route -output_drc route_drc.rpt -droute_end_iter 64 -verbose 1",
      f"write_def {HERE}/nfc_afe_ana.def", "exit"]
open(f"{HERE}/route.tcl", "w").write("\n".join(t) + "\n")
json.dump(dict(W=W, H=H, pl=pl), open(f"{HERE}/place.json", "w"), indent=1)
