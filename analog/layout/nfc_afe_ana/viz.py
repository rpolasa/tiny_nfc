import json, matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
J = json.load(open("devs.json")); P = json.load(open("place.json")); g = J["geo"]
f, a = plt.subplots(figsize=(6, 6 * P["H"] / P["W"]))
col = {"mos": "#9ecae1", "res": "#fdae6b", "cap": "#a1d99b"}
for d in J["devs"]:
    b = g[d["key"]]["bbox"]; x, y = P["pl"][d["inst"]]
    c = "#fcbba1" if d["key"].startswith(("p", "pl")) and d["kind"] == "mos" else col[d["kind"]]
    a.add_patch(Rectangle((x, y), b[2] - b[0], b[3] - b[1], fc=c, ec="k", lw=0.3))
    if d["kind"] != "mos" or (b[3]-b[1]) > 8: a.text(x + 0.3, y + 0.3, d["inst"], fontsize=4, rotation=90)
a.add_patch(Rectangle((0, 0), P["W"], P["H"], fill=False, ec="r"))
a.set_xlim(-2, P["W"] + 2); a.set_ylim(-2, P["H"] + 2); a.set_aspect(1)
f.savefig("place.png", dpi=150, bbox_inches="tight")
