import klayout.db as db, klayout.lay as lay, re, json, sys, importlib.util
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt, matplotlib.image as mpimg
from matplotlib.patches import Rectangle, Patch
L = "/home/claude/v7/analog/layout/nfc_envpd"
W, H = 108.0, 203.2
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
import glob
for f in glob.glob("/home/claude/envc3/cells/*.lef"):
    m = re.search(r"SIZE ([\d.]+) BY ([\d.]+)", open(f).read()); size[f.split("/")[-1][:-4]] = (2 * float(m.group(1)), 2 * float(m.group(2)))  # magic writes these LEFs at half scale
comp = {}
for m in re.finditer(r"- (\S+) (\S+) \+ (?:FIXED|PLACED) \( (\d+) (\d+) \) (\S+)", open(f"{L}/nfc_envpd.def").read()):
    n, mac, x, y, o = m.groups(); w, h = size.get(mac, (1, 1))
    if o in ("E", "W", "FE", "FW"): w, h = h, w
    comp[n] = (int(x) / 1000, int(y) / 1000, w, h, mac)
grp = {"bn": ("bias NMOS 3x3 (b1 centre, b2 x8)", "#e11d48"), "bp": ("PMOS mirror row (b3/b4, tail et, load g2)", "#9333ea"),
       "fol": ("peak follower ef in the centre of 8 vz replicas", "#2563eb"), "folf": ("vzl (2) inside the vzf replica (8)", "#0891b2"),
       "snkz": ("e0 in the centre of the 8 vz sinks", "#16a34a"), "snkl": ("vzl sinks", "#65a30d"), "snkf": ("vzf sinks", "#4d7c0f"),
       "cmp": ("comparator lvt input pair e1/e2", "#ea580c"), "cml": ("comparator mirror e3/e4", "#ca8a04")}
member = {}
for a, (t, Wd, Ld, rows) in AR.ARRAYS.items():
    for r in AR.full_rows(a):
        for n in r: member[n] = a
render("/tmp/img/envpd_full.png", (0, 0, W, H), (1080, 2032))
fig, ax = plt.subplots(figsize=(8.2, 13.5), dpi=130)
ax.imshow(mpimg.imread("/tmp/img/envpd_full.png"), extent=(0, W, 0, H))
for n, (x, y, w, h, mac) in comp.items():
    a = member.get(n.replace("/", "."))
    if n.startswith("XDM"):
        ax.add_patch(Rectangle((x, y), w, h, fill=True, fc="#888", alpha=0.45, ec="#444", lw=0.6))
    elif a:
        ax.add_patch(Rectangle((x, y), w, h, fill=False, ec=grp[a][1], lw=1.8))
    elif mac.startswith("dt_c"):
        ax.add_patch(Rectangle((x, y), w, h, fill=False, ec="#b45309", lw=1.6, ls="--"))
        ax.text(x + w / 2, y + h / 2, n[1:], ha="center", va="center", fontsize=8, fontweight="bold")
    elif mac.startswith("dt_r"):
        ax.add_patch(Rectangle((x, y), w, h, fill=False, ec="#be185d", lw=0.8, ls=":"))
hand = [Patch(fc="none", ec=c, lw=2, label=l) for l, c in grp.values()] + [Patch(fc="#888", alpha=0.45, ec="#444", label="end dummies (38)"), Patch(fc="none", ec="#b45309", ls="--", label="MIM caps"), Patch(fc="none", ec="#be185d", ls=":", label="xhigh-poly resistors")]
ax.legend(handles=hand, loc="upper center", bbox_to_anchor=(0.5, -0.04), ncol=2, fontsize=7.5, frameon=False)
ax.set_xlim(0, W); ax.set_ylim(0, H); ax.set_aspect("equal"); ax.set_xlabel("x (um)"); ax.set_ylabel("y (um)")
ax.set_title("nfc_envpd layout (108 x 203.2 um): matched arrays colour-coded", fontsize=10)
plt.tight_layout(); plt.savefig("nfc_envpd_matched.png"); print("ok", len(comp), sum(1 for n in comp if member.get(n)))
# zooms for the key arrays
def zoom(arrs, name, title, pad=2.0):
    xs = [comp[n] for n in comp if member.get(n) in arrs]
    x0 = min(c[0] for c in xs) - pad; y0 = min(c[1] for c in xs) - pad; x1 = max(c[0] + c[2] for c in xs) + pad; y1 = max(c[1] + c[3] for c in xs) + pad
    k = 40; render(f"/tmp/img/z_{name}.png", (x0, y0, x1, y1), (int((x1 - x0) * k), int((y1 - y0) * k)))
    fig, ax = plt.subplots(figsize=(7, 7 * (y1 - y0) / (x1 - x0) + 0.8), dpi=130)
    ax.imshow(mpimg.imread(f"/tmp/img/z_{name}.png"), extent=(x0, x1, y0, y1))
    for n in comp:
        if member.get(n) in arrs or (n.startswith("XDM") and any(n.startswith("XDM" + a) for a in arrs)):
            x, y, w, h, _ = comp[n]; a = member.get(n)
            ax.add_patch(Rectangle((x, y), w, h, fill=n.startswith("XDM"), fc="#888", alpha=0.35 if n.startswith("XDM") else 1, ec=grp[a][1] if a else "#444", lw=1.6))
            ax.text(x + w / 2, y + h + 0.25, n[1:] if not n.startswith("XDM") else "dummy", ha="center", va="bottom", fontsize=6.5)
    ax.set_xlim(x0, x1); ax.set_ylim(y0, y1); ax.set_aspect("equal"); ax.set_title(title, fontsize=9)
    plt.tight_layout(); plt.savefig(f"zoom_{name}.png"); plt.close(fig)
zoom(["fol"], "follower", "Peak follower ef at the centre of its 8 vz replicas ez (3x3 common centroid), end dummies")
zoom(["cmp", "cml"], "comparator", "Comparator: lvt input pair e1/e2 and mirror e3/e4, adjacent, same orientation, end dummies")
zoom(["bn", "snkz"], "bias_sinks", "Bias NMOS 3x3 (b1 centre) and follower sinks 3x3 (e0 centre)")
print("zooms ok")
