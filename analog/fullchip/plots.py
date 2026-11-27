import json, glob, numpy as np, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from rawread import read_raw
from vcd import read_vcd
import orch
T = orch.T
plt.rcParams.update({"font.size": 8, "axes.titlesize": 9, "axes.labelsize": 8, "lines.linewidth": 0.8,
                     "axes.grid": True, "grid.alpha": 0.3, "figure.dpi": 130})
C = dict(rd="#1f4e79", tank="#7a3b00", pin="#2e7d32", g1="#6a1b9a", dig="#333333", lm="#c62828", p="#ef6c00")

def chunk_for(t):
    for jd in sorted(glob.glob("ch/*")):
        j = json.load(open(f"{jd}/job.json"))
        if j["sim"][0] + 2e-6 <= t <= j["sim"][1] and glob.glob(f"{jd}/out.raw"): return jd, j
    return None, None

def load_win(t0, t1):
    jd, j = chunk_for(t0)
    r = read_raw(f"{jd}/out.raw"); t = r["time"] + j["sim"][0]
    m = (t >= t0) & (t <= t1)
    return {k: v[m] for k, v in r.items() if k != "time"} | {"t": t[m]}

def dig(ax, V, name, t0, t1, y0, lab, h=0.8, color=C["dig"]):
    tt, vv = V[name]
    i0 = max(np.searchsorted(tt, t0) - 1, 0); i1 = np.searchsorted(tt, t1)
    tt = np.r_[t0, tt[i0+1:i1], t1]; vv = np.r_[vv[i0], vv[i0+1:i1], vv[i1-1] if i1 > 0 else vv[0]]
    ax.step((tt - t0)*1e6, y0 + h*vv, where="post", color=color)
    ax.text(-0.01, y0 + h/2, lab, transform=ax.get_yaxis_transform(), ha="right", va="center", fontsize=7)

def busval(V, name, t):
    tt, vv = V[name]; i = np.searchsorted(tt, t, side="right") - 1
    return vv[max(i, 0)]

def env_cache(jd):
    """per-carrier-cycle peak |v(tank)|, |I_reader|, |v(pin)-dc| for a chunk (cached)"""
    fn = f"{jd}/env.npz"
    if glob.glob(fn): return dict(np.load(fn))
    j = json.load(open(f"{jd}/job.json")); r = read_raw(f"{jd}/out.raw"); t = r["time"] + j["sim"][0]
    n0 = int(np.ceil(j["nom"][0]/T)); n1 = int(np.floor(min(j["nom"][1], t[-1])/T))
    tu = (np.arange(n0*32, n1*32) * T/32)
    out = {"tc": np.arange(n0, n1)*T}
    for k, name in [("tank", "v(tank)"), ("ir", "i(vsense)"), ("pin", "v(pin)")]:
        x = np.interp(tu, t, r[name]).reshape(-1, 32)
        out[k] = (x.max(1) - x.min(1))/2
    np.savez(fn, **out); return out

def all_env():
    E = []
    for jd in sorted(glob.glob("ch/*")):
        if glob.glob(f"{jd}/out.raw"): E.append(env_cache(jd))
    tc = np.concatenate([e["tc"] for e in E]); o = np.argsort(tc)
    return {k: np.concatenate([e[k] for e in E])[o] for k in E[0]}
