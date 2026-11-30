#!/usr/bin/env python3
"""Summarise analog/ana/res3/*.log (corners_v7.py output) as a markdown table, one row per run."""
import glob, os, sys
H = os.path.dirname(os.path.abspath(__file__))
def f(x, k=1e3, d=0):
    try: v = float(x)
    except: return "-"
    return "silent" if v != v else f"{v:.2f}" if k == 1 else f"{v:.0f}"
rows = []
for p in sorted(glob.glob(f"{H}/res3/*.log")):
    if p.endswith("ad_main_tt.log"): continue
    for ln in open(p):
        if not ln.startswith("corner="): continue
        r = dict(kv.split("=", 1) for kv in ln.split())
        rows.append((os.path.basename(p)[:-4], r))
print("| run | corner | VDD | A pk (V) | mode | MPD margin (us) | env margin (us) | env release (ns) | false pause |")
print("|---|---|---|---|---|---|---|---|---|")
for n, r in rows:
    fp = "yes" if "True" in (r["mp_false"], r["env_false"]) else "none"
    print(f"| {n} | {r['corner']} {r['temp']} C | {r['vdd']} | {r['amp']} | {r['mode']} | {f(r['mp_margin_us'],1)} | "
          f"{f(r['env_margin_us'],1)} | {f(r['env_release_after_first_edge_ns'],0)} | {fp} |")
