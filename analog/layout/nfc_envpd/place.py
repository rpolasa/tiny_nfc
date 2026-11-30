"""Placement + OpenROAD routing script generation for nfc_envpd (v7 envelope pause detector macro).
Same flow and rules as nfc_afe_ana macro v4 (../nfc_afe_ana/place.py):
  * device cells from devgen.py (devs.json), matched arrays with end dummies from arrays.py
  * shelves of height SH; MIM caps only inside [CXMIN, CXMAX] so the side zones keep met4 free for PDN stripes
  * split supply trees VDD_A/VSS_A (bias, followers, divider, comparator) and VDD_D/VSS_D (Schmitt, inverters,
    transmission gates), 3x-width NDR, merged into single VDD/VSS straps when the layout is written
  * routing met1-met3, capm.11 keep-outs as met3 obstructions taken from the real cell LEF origin
Usage (from build.sh): python3 place.py   [env W=<macro width um>]"""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from arrays import ARRAYS, full_rows
J = json.load(open(f"{HERE}/devs.json"))
geo, devs = J["geo"], J["devs"]
W = float(os.environ.get("W", "108.0"))
XMIN, XMAX = 1.0, W - 1.0
CXMIN, CXMAX = 1.0, W - 1.0
SH, GX, GY, GS = 26.8, 2.0, 1.0, 2.5          # GX 2.0: the looser spacing that removed li1 routing in the ECO
STRAP = 3.0
HMAX = float(os.environ.get("HMAX", "205.0"))  # analog column height budget (top 18 um kept for pin routes)
def san(n): return n.replace(".", "_")
def size(k):
    b = geo[k]["bbox"]; return b[2] - b[0], b[3] - b[1]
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

inarr = {n for a in ARRAYS for r in full_rows(a) for n in r}
def D(*names): return [("dev", n) for n in names]
def A(*names): return [("arr", n) for n in names]
def pre(*ps):
    return [("dev", d["inst"]) for d in devs if d["inst"].startswith(ps) and d["inst"] not in inarr]

# ---- placement
# right: the five MIM caps stacked in one column (rf_in coupling cap at the bottom, next to the rf_in pin);
#        no core PDN stripe crosses this macro (pdn_cfg.tcl puts the stripes in the gaps), so caps may use the
#        whole width
# left : everything else in signal order, shelf-packed (shelf height SH, items stacked in columns inside a
#        shelf as in macro v4), so each block stays together and blocks follow the signal flow bottom-up
pl = {}
CAPS = ["XCin", "XCe", "XCz", "XCkl", "XCkh"]
capw = max(size(DEV[c]["key"])[0] for c in CAPS)
cx = W - 1.0 - capw
yy = STRAP + 2.0
for c in CAPS:
    w, h = size(DEV[c]["key"]); place_item(("dev", c), cx + (capw - w) / 2, yy, pl); yy += h + GS
cap_top = yy - GS
LX0, LX1 = XMIN, cx - 5.0                 # 5 um clear of the cap column (pin access next to the caps)
def pack_left(items, y0):
    """first-fit decreasing-height shelf packing (FFDH) of the left region: shelves are opened by the tallest
    remaining item; matched devices are already grouped in arrays, so their matching does not depend on this order"""
    order = sorted(items, key=lambda it: -item_dims(it)[1])
    shelves = []                                       # [y, h, x_next]
    top = y0
    for it in order:
        w, h = item_dims(it)
        assert w <= LX1 - LX0 + 1e-6, (it, w, "wider than the left region")
        for sh in shelves:
            if h <= sh[1] + 1e-6 and sh[2] + w <= LX1 + 1e-6:
                place_item(it, sh[2], sh[0], pl); sh[2] += w + GX; break
        else:
            ys = top if not shelves else top + GS
            shelves.append([ys, h, LX0 + w + GX]); place_item(it, LX0, ys, pl); top = ys + h
    return top
ITEMS = (
    # input bias network + mid-rail reference (rf_in at the bottom)
    pre("XRin", "XRv1", "XRv2") + D("Xcv")
    # peak follower, replicas, sinks, Re
    + A("fol", "folf", "snkz", "snkl", "snkf") + pre("XRe")
    # bias + start-up, fixed-threshold current source and string
    + A("bn", "bp") + pre("XRb") + D("Xs1", "Xs2", "Xs3", "Xfp") + pre("XRf")
    # adaptive divider, reference select
    + pre("XRka", "XRkm", "XRkb") + pre("Xri.", "Xre.") + D("Xxi", "Xxj")
    # threshold select, hysteresis switches, comparator, gain stage, Schmitt, drivers, test-mux gates (top pins)
    + pre("Xsd", "Xsr", "Xth.", "Xtl.") + A("cmp", "cml") + D("Xg1") + pre("Xs.", "Xa.", "Xo.", "Xm_")
)
left_top = pack_left(ITEMS, STRAP + 2.0)
y = max(left_top, cap_top) + GS
seen = set(pl); missing = [d["inst"] for d in devs if d["inst"] not in seen]
assert not missing, f"unplaced devices: {missing}"
H = round(y - GS + 2.0 + STRAP, 2)
print(f"macro {W} x {H}  ({len(pl)} devices)")
assert H <= HMAX, f"macro height {H} > {HMAX}: increase W (env W=...)"

# ---- supply domains for routing (see ../nfc_afe_ana/place.py): switching cells on their own trees
DOM_D = ("Xs.", "Xa.", "Xo.", "Xm_", "Xri.", "Xre.", "Xsd", "Xsr", "Xth.", "Xtl.", "Xxi", "Xxj")
def dom(inst): return "D" if inst.startswith(DOM_D) else "A"
def dnet(inst, n): return f"{n}_{dom(inst)}" if n in ("VDD", "VSS") else n
PWR_NETS = ["VDD_A", "VDD_D", "VSS_A", "VSS_D"]
# strap pin segments used for routing (one BPin per BTerm); D domain on the right, next to the logic
STRAP_PINS = {"VDD_A": [(0.0, W * 0.55)], "VDD_D": [(W * 0.62, W)], "VSS_A": [(0.0, W * 0.55)], "VSS_D": [(W * 0.62, W)]}

# ---- structural verilog
pins_of = {"mos": ("d", "g", "s", "b"), "res": ("r1", "r2", "b"), "cap": ("c1", "c2")}
SIG_PORTS = ["rf_in", "pause_env", "tmx", "ext", "s_env", "s_thr", "s_vz", "s_thl", "s_ecmp", "thr_ext", "th_ad", "th_fl", "th_fh"]
ports = SIG_PORTS + PWR_NETS
nets = set()
v = [f"module nfc_envpd ({', '.join(ports)});"] + [f"  inout {p};" for p in ports]
body = []
for d in devs:
    conn = ", ".join(f".{p}({dnet(d['inst'], san(d[p]))})" for p in pins_of[d["kind"]])
    nets.update(dnet(d["inst"], san(d[p])) for p in pins_of[d["kind"]])
    body.append(f"  {geo[d['key']]['cell']} {san(d['inst'])} ({conn});")
v += [f"  wire {n};" for n in sorted(nets - set(ports))] + body + ["endmodule"]
open(f"{HERE}/nfc_envpd_dev.v", "w").write("\n".join(v) + "\n")

# ---- OpenROAD script
P = os.environ.get("PDK_ROOT", "/foss/pdks") + "/sky130A/libs.ref/sky130_fd_sc_hd"
t = [f"read_liberty {P}/lib/sky130_fd_sc_hd__tt_025C_1v80.lib",   # sets the command units (newer OpenROAD needs them)
     f"read_lef {P}/techlef/sky130_fd_sc_hd__nom.tlef", f"read_lef {P}/lef/sky130_fd_sc_hd.lef"]
t += [f"read_lef {HERE}/cells/{geo[k]['cell']}.lef" for k in sorted(geo)]
t += [f"read_verilog {HERE}/nfc_envpd_dev.v", "link_design nfc_envpd",
      f'initialize_floorplan -die_area "0 0 {W} {H}" -core_area "0 0 {W} {H}" -site unithd',
      "make_tracks", "set block [ord::get_db_block]", "set tech [ord::get_db_tech]"]
for d in devs:
    x, y0 = pl[d["inst"]]
    t.append(f"set i [$block findInst {san(d['inst'])}]; $i setOrient R0; $i setLocation [expr int({x}*1000)] [expr int({y0}*1000)]; $i setPlacementStatus FIRM")
SIG_PIN_RECTS = {}
def bpin(name, layer, x0, y0, x1, y1):
    if not name.startswith(("VDD", "VSS")): SIG_PIN_RECTS[name] = [layer, x0, y0, x1, y1]
    return [f"set bt [$block findBTerm {name}]", "set bp [odb::dbBPin_create $bt]",
            f"odb::dbBox_create $bp [$tech findLayer {layer}] [expr int({x0}*1000)] [expr int({y0}*1000)] [expr int({x1}*1000)] [expr int({y1}*1000)]",
            "$bp setPlacementStatus FIRM"]
for n, segs in STRAP_PINS.items():
    for x0, x1 in segs:
        y0, y1 = (0, STRAP) if n.startswith("VSS") else (H - STRAP, H)
        t += bpin(n, "met3", x0, y0, x1, y1)
def gaps(segs):
    g, x = [], 0.0
    for a, b in sorted(segs):
        if a > x: g.append((x, a))
        x = max(x, b)
    if x < W: g.append((x, W))
    return g
for rail, (y0, y1) in (("VSS", (0, STRAP)), ("VDD", (H - STRAP, H))):
    segs = [sg for n, ss in STRAP_PINS.items() if n.startswith(rail) for sg in ss]
    for a, b in gaps(segs):
        t.append(f"odb::dbObstruction_create $block [$tech findLayer met3] [expr int({a}*1000)] [expr int({y0}*1000)] [expr int({b}*1000)] [expr int({y1}*1000)]")
# analog pins on the bottom edge (rf_in under the coupling cap column, ext at the left); controls/outputs on top
t += bpin("rf_in", "met2", cx + 2.0, 0, cx + 2.5, 1.0) + bpin("ext", "met2", 6.0, 0, 6.5, 1.0)
top_pins = ["pause_env", "tmx", "s_env", "s_thr", "s_vz", "s_thl", "s_ecmp", "thr_ext", "th_ad", "th_fl", "th_fh"]
for i, p in enumerate(top_pins):
    x = 4.0 + 3.68 * i
    t += bpin(p, "met2", x, H - 1.0, x + 0.5, H)
# capm.11 keep-out: met3 obstructions around every MIM cap (offsets from the real cell LEF origin, as in the ECO fix)
for d in devs:
    for r in geo[d["key"]]["keepout"]:
        b = geo[d["key"]]["bbox"]; x, y0 = pl[d["inst"]]
        ox, oy = x - b[0], y0 - b[1]
        t.append(f"odb::dbObstruction_create $block [$tech findLayer met3] [expr int({r[0]+ox:.3f}*1000)] [expr int({r[1]+oy:.3f}*1000)] [expr int({r[2]+ox:.3f}*1000)] [expr int({r[3]+oy:.3f}*1000)]")
NDR_W = os.environ.get("NDR_W", "*3")
t += [f"create_ndr -name PWR -spacing {{*1}} -width {{{NDR_W}}}"]
t += [f"assign_ndr -ndr PWR -net {n}" for n in PWR_NETS]
t += ["set_routing_layers -signal met1-met3",
      "global_route -verbose",
      "detailed_route -output_drc route_drc.rpt -bottom_routing_layer met1 -top_routing_layer met3 -droute_end_iter 64 -verbose 1",
      f"write_def {HERE}/nfc_envpd.def", "exit"]
open(f"{HERE}/route.tcl", "w").write("\n".join(t) + "\n")
json.dump(dict(W=W, H=H, pl=pl, strap_pins=STRAP_PINS, sig_pins=SIG_PIN_RECTS), open(f"{HERE}/place.json", "w"), indent=1)
