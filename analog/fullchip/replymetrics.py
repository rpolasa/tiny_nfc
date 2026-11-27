import json, glob, numpy as np, orch
from rawread import read_raw
from edges import edges
T = orch.T
def metrics(k):
    out = dict(pin_on=[], pin_off=[], pmin=[], pmax=[], vt=[], pause=[], miss=0)
    for d in sorted(glob.glob(f"ch/t{k}_*")):
        j = json.load(open(f"{d}/job.json")); r = read_raw(f"{d}/out.raw"); t = r["time"] + j["sim"][0]
        a, b = j["nom"]; m = (t >= a) & (t <= b); tt = t[m]
        tu = np.arange(int(np.ceil(a/T))*32, int(b/T)*32) * (T/32)
        pc = np.interp(tu, tt, r["v(pin)"][m]).reshape(-1, 32); pa = (pc.max(1) - pc.min(1))/2
        gc = np.interp(tu, tt, r["v(lmg)"][m]).reshape(-1, 32).mean(1)
        out["pin_on"].append(pa[gc > 0.95].min()); out["pin_off"].append(pa[gc < 0.05].max())
        ce, cv = edges(tt, r["v(clk)"][m], 0.9); cr = ce[cv]; p = np.diff(cr)/T
        out["pmin"].append(p.min()); out["pmax"].append(p.max()); out["miss"] += int((p > 1.5).sum())
        out["vt"].append(r["v(xana.vt)"][m].max()); out["pause"].append(r["v(pause)"][m].max())
    return dict(pin_on_mV=min(out["pin_on"])*1e3, pin_off_mV=max(out["pin_off"])*1e3, period_min=min(out["pmin"]),
                period_max=max(out["pmax"]), missing_edges=out["miss"], vt_max=max(out["vt"]), pause_max=max(out["pause"]))
if __name__ == "__main__":
    import sys
    for k in map(int, sys.argv[1:]): print(k, metrics(k))
