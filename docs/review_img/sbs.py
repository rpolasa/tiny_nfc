"""Schematic (left) and the matching layout region (right) for each envelope-detector schematic page."""
import klayout.db as db, klayout.lay as lay, re, glob, importlib.util, numpy as np
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt, matplotlib.image as mpimg
from matplotlib.patches import Rectangle
L = "/home/claude/v7/analog/layout/nfc_envpd"; W, H = 108.0, 203.2
def render(out, box, px):
    lv = lay.LayoutView(); lv.set_config("background-color", "#ffffff"); lv.set_config("grid-visible", "false")
    lv.load_layout(f"{L}/nfc_envpd.gds", True); lv.max_hier(); lv.clear_layers()
    cols = {(64,20):"#9999ff",(65,20):"#7fd07f",(66,20):"#ff7070",(67,20):"#b070b0",(68,20):"#6f8fff",(69,20):"#ff70ff",(70,20):"#40c0c0",(71,20):"#d09030",(89,44):"#ffb030",(86,20):"#ffc0c0"}
    for (ln, dt), c in cols.items():
        p = lay.LayerPropertiesNode(); p.source = f"{ln}/{dt}@1"; p.fill_color = int(c[1:], 16); p.frame_color = int(c[1:], 16)
        p.dither_pattern = 1 if ln >= 68 and ln != 89 else 0; p.width = 1; lv.insert_layer(lv.end_layers(), p)
    lv.zoom_box(db.DBox(*box)); lv.save_image(out, px[0], px[1])
spec = importlib.util.spec_from_file_location("ar", f"{L}/arrays.py"); AR = importlib.util.module_from_spec(spec); spec.loader.exec_module(AR)
size = {}
for f in glob.glob("/home/claude/envc3/cells/*.lef"):
    m = re.search(r"SIZE ([\d.]+) BY ([\d.]+)", open(f).read()); size[f.split("/")[-1][:-4]] = (2 * float(m.group(1)), 2 * float(m.group(2)))
comp = {}
for m in re.finditer(r"- (\S+) (\S+) \+ (?:FIXED|PLACED) \( (\d+) (\d+) \) (\S+)", open(f"{L}/nfc_envpd.def").read()):
    n, mac, x, y, o = m.groups(); w, h = size.get(mac, (1, 1))
    if o in ("E", "W", "FE", "FW"): w, h = h, w
    comp[n] = (int(x) / 1000, int(y) / 1000, w, h)
member = {n: a for a, (t, Wd, Ld, rows) in AR.ARRAYS.items() for r in AR.full_rows(a) for n in r}
def base(n):
    s = n[1:]
    if "_X" in s: return s.split("_X")[0]
    m = re.match(r"^(R(?:ka|kb|km|v1|v2|in))[a-g]$", s) or re.match(r"^(Rf\d)[pq]$", s)
    if m: return m.group(1)
    return re.sub(r"_\d+$", "", s)
PAGES = [
 ("p1_bias", "1. Bias and start-up", "b1 b2 Rb b3 b4 s1 s2 s3", "bn bp"),
 ("p2_follow", "2. Input, peak follower, replicas and fixed taps", "Cin Rin Rv1 Rv2 cv ef e0 Ce Re ez z0 Cz el l0 ezf zf0 fp Rf1 Rf2 Rf3 Rf4", "fol folf snkz snkl snkf"),
 ("p3_thr", "3. Threshold network and hysteresis", "xi xj ri re Rka Rkm Rkb Ckh Ckl sd1 sd2 sd3 sr1 sr2 sr3 th tl", ""),
 ("p4_cmp", "4. Comparator, gain stage and output", "et e1 e2 e3 e4 g1 g2 s a o", "cmp cml bp"),
 ("p5_cells", "5. Cells: 6T Schmitt (s), inverters (a, o), transmission gates (TG)", "s a o th tl sd1 sd2 sd3 sr1 sr2 sr3 ri re", ""),
]
PAL = ["#e11d48", "#2563eb", "#16a34a", "#ea580c", "#9333ea", "#0891b2", "#ca8a04", "#db2777", "#4d7c0f", "#7c3aed", "#0f766e", "#b45309",
       "#be123c", "#1d4ed8", "#15803d", "#c2410c", "#6d28d9", "#0e7490", "#a16207", "#9d174d", "#3f6212"]
for fn, title, bases, arrs in PAGES:
    bs = bases.split(); arr = set(arrs.split())
    sel = {n: v for n, v in comp.items() if base(n) in bs}
    dums = {n: v for n, v in comp.items() if n.startswith("XDM") and member.get(n) in arr}
    allb = list(sel.values()) + list(dums.values())
    x0 = max(0, min(v[0] for v in allb) - 3); y0 = max(0, min(v[1] for v in allb) - 3)
    x1 = min(W, max(v[0] + v[2] for v in allb) + 3); y1 = min(H, max(v[1] + v[3] for v in allb) + 3)
    bw, bh = x1 - x0, y1 - y0; sc = 1600 / max(bw, bh)
    render(f"/tmp/img/{fn}_lay.png", (x0, y0, x1, y1), (int(bw * sc), int(bh * sc)))
    sch = mpimg.imread(f"sch/{fn}.png"); sa = sch.shape[1] / sch.shape[0]; la = bw / bh
    ws, wl = 15.0, max(5.0, min(8.0, 8.0 * la / 0.62))
    hgt = max(ws / sa, wl / la) + 0.6; fig = plt.figure(figsize=(ws + wl + 0.4, hgt), dpi=140)
    gs = fig.add_gridspec(1, 2, width_ratios=[ws, wl], wspace=0.03)
    a0 = fig.add_subplot(gs[0]); a0.imshow(sch); a0.axis("off"); a0.set_title("schematic", fontsize=11)
    a1 = fig.add_subplot(gs[1]); a1.imshow(mpimg.imread(f"/tmp/img/{fn}_lay.png"), extent=(x0, x1, y0, y1))
    # dim everything that is not on this page
    a1.add_patch(Rectangle((x0, y0), bw, bh, fc="white", alpha=0.55, ec="none", zorder=2))
    col = {b: PAL[i % len(PAL)] for i, b in enumerate(bs)}
    for n, (x, y, w, h) in sel.items():
        a1.imshow(mpimg.imread(f"/tmp/img/{fn}_lay.png"), extent=(x0, x1, y0, y1), zorder=3,
                  clip_path=a1.add_patch(Rectangle((x, y), w, h, fc="none", ec="none", zorder=3)))
        a1.add_patch(Rectangle((x, y), w, h, fill=False, ec=col[base(n)], lw=1.6, zorder=4))
    for n, (x, y, w, h) in dums.items():
        a1.add_patch(Rectangle((x, y), w, h, fc="#777", alpha=0.45, ec="#333", lw=0.6, zorder=4))
    for n, (x, y, w, h) in sel.items():          # every placed device labelled with its schematic name
        big = w * h > 300
        a1.text(x + w / 2, y + h / 2, base(n), ha="center", va="center", fontsize=8.5 if big else 5.5, fontweight="bold", color=col[base(n)], zorder=6,
                bbox=dict(fc="white", ec="none", alpha=0.8, boxstyle="round,pad=0.05"))
    a1.set_xlim(x0, x1); a1.set_ylim(y0, y1); a1.set_aspect("equal"); a1.tick_params(labelsize=7)
    a1.set_xlabel("x (um)", fontsize=8); a1.set_title("layout (nfc_envpd.gds); grey = end dummies, faded = other blocks", fontsize=10)
    fig.suptitle(title, fontsize=13, y=0.995); plt.savefig(f"sbs_{fn}.png", bbox_inches="tight"); plt.close(fig)
    print(fn, len(sel), len(dums), (round(x0,1), round(y0,1), round(x1,1), round(y1,1)), [b for b in bs if not any(base(n) == b for n in sel)])
