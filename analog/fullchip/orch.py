"""Orchestrator: SPICE chunks (reader frames / tag replies) + gate-level runs, spliced at the AFE outputs."""
import os, sys, json, subprocess, numpy as np
from multiprocessing import Pool
from sysnet import P, derived, netlist
from rawread import read_raw
from edges import edges
FC = 13.56e6; T = 1/FC
PRE, POST, MARGIN = 4e-6, 3e-6, 0.3e-6
RISE_PH, FALL_PH = 48.43e-9, 11.18e-9        # steady-state nfc_afe_ana clk phase vs carrier (measured, t20.py)
D = derived(P)
TL = json.load(open("timeline.json"))
PAUSES = [(a*T, b*T) for s in TL for (a, b) in s["pauses"]]   # absolute driver-off intervals (s)
SPICEINIT = "set ngbehavior=hsa\nset ng_nomodcheck\nset skywaterpdk\nset num_threads=1\n"

def lm_events(fn="lm_events.txt"):
    ev = [tuple(map(int, l.split())) for l in open(fn) if l.strip()]
    return [(t*1e-12, v) for t, v in ev]

def lm_on_intervals(ev):
    out = []; t0 = None
    for t, v in ev:
        if v == 1 and t0 is None: t0 = t
        elif v == 0 and t0 is not None: out.append((t0, t)); t0 = None
    return out

def chunks(activity, start, end, target):
    """split [start,end] at quiet points so that [split-PRE-1us, split+0.5us] has no activity"""
    act = sorted(activity); cuts = [start]; t = start
    while end - t > 1.5*target:
        want = t + target
        best = None
        for i in range(len(act)-1):
            q0, q1 = act[i][1] + 1.0e-6 + PRE, act[i+1][0] - 0.5e-6     # admissible split range
            if q1 > q0:
                c = min(max(want, q0), q1)
                c = (np.floor(c/T) + 0.33) * T                 # mid-cycle (between fall and rise)
                if c > t + 0.4*target and (best is None or abs(c-want) < abs(best-want)): best = c
        if best is None or best >= end - 0.4*target: break
        cuts.append(best); t = best
    cuts.append(end)
    return [(cuts[i], cuts[i+1]) for i in range(len(cuts)-1)]

def plan(kind, lm_fn=None, target=130e-6):
    jobs = []
    if kind == "reader":
        for k, s in enumerate(TL):
            p = [(a*T, b*T) for a, b in s["pauses"]]
            w0 = 0.0 if k == 0 else p[0][0] - 2e-6
            w1 = p[-1][1] + POST
            for j, (a, b) in enumerate(chunks(p, w0, w1, target)):
                jobs.append(dict(name=f"r{k}_{j}", frame=s["name"], nom=(a, b),
                                 sim=(max(0.0, a - PRE) if a > 0 else 0.0, b + MARGIN)))
    else:
        lmi = lm_on_intervals(lm_events(lm_fn))
        # group LM intervals into replies (gaps > 50 us)
        groups = [[lmi[0]]]
        for iv in lmi[1:]:
            if iv[0] - groups[-1][-1][1] > 50e-6: groups.append([iv])
            else: groups[-1].append(iv)
        for k, g in enumerate(groups):
            w0, w1 = g[0][0] - 2e-6, g[-1][1] + POST
            for j, (a, b) in enumerate(chunks(g, w0, w1, target)):
                jobs.append(dict(name=f"t{k}_{j}", frame=f"reply {k}", nom=(a, b), sim=(a - PRE, b + MARGIN)))
    return jobs

def pwl_env(t0, t1):
    """driver envelope in local time of a chunk starting at absolute t0"""
    pts = [(0.0, 0.0), (0.2e-6, 1.0)] if t0 > 0 else [(0.0, 0.0), (0.2e-6, 1.0)]
    for a, b in PAUSES:
        if b < t0 or a > t1: continue
        la, lb = a - t0, b - t0
        if la <= 0.25e-6: continue
        pts += [(la, 1.0), (la + 1e-9, 0.0), (lb, 0.0), (lb + 1e-9, 1.0)]
    pts.append((t1 - t0 + 1e-6, 1.0))
    return " ".join(f"{t:.6e} {v:g}" for t, v in pts)

def pwl_lm(t0, t1, ev, dly, tr, hi):
    pts = [(0.0, 0.0)]
    for t, v in ev:
        lt = t - t0 + dly
        if lt <= 1e-9 or lt > t1 - t0: continue
        pts += [(lt, 1 - v), (lt + tr, v)]
    pts.append((t1 - t0 + 1e-6, pts[-1][1]))
    return " ".join(f"{t:.6e} {v*hi:g}" for t, v in pts)

def run_job(job):
    d = job["dir"]; os.makedirs(d, exist_ok=True)
    open(f"{d}/.spiceinit", "w").write(SPICEINIT)
    t0, t1 = job["sim"]
    ev = lm_events(job["lm"]) if job.get("lm") else []
    lm_g = pwl_lm(t0, t1, ev, D["lm_dly"], D["lm_tr"], 1.0) if ev else "0 0"
    lm_c = pwl_lm(t0, t1, ev, 0.0, 0.2e-9, D["vdd"]) if ev else "0 0"
    s = netlist(D, pwl_env(t0, t1), "@@LM@@", t1 - t0, maxstep=0.5e-9)
    s = s.replace("Vlmg lmg0 0 PWL(@@LM@@)", f"Vlmg lmg0 0 PWL({lm_g})")
    s = s.replace(f"sin({2*np.pi*FC:.9g}*time)", f"sin({2*np.pi*FC:.9g}*(time+{t0:.12e}))")
    assert "@@LM@@" not in s and "(time+" in s, s[:3000]
    open(f"{d}/tb.spice", "w").write(s)
    with open(f"{d}/log.txt", "w") as lf:
        subprocess.run(["ngspice", "-b", "tb.spice"], cwd=d, stdout=lf, stderr=subprocess.STDOUT)
    r = read_raw(f"{d}/out.raw"); t = r["time"] + t0
    ce, cv = edges(t, r["v(clk)"], D["vdd"]/2); pe, pv = edges(t, r["v(pause)"], D["vdd"]/2)
    np.savez(f"{d}/edges.npz", ce=ce, cv=cv, pe=pe, pv=pv, t0=t0)
    return job["name"]

def run_all(jobs, nproc=int(os.environ.get("NPROC", "2"))):
    jobs = sorted(jobs, key=lambda j: -(j["sim"][1]-j["sim"][0]))
    with Pool(nproc) as p:
        for n in p.imap_unordered(run_job, jobs): print("done", n, flush=True)

def synth(a, b):
    """steady AFE clock edges in [a,b) and pause=0"""
    k0, k1 = int(np.floor(a/T)) - 1, int(np.ceil(b/T)) + 1
    k = np.arange(k0, k1)
    r = k*T + RISE_PH; f = k*T + FALL_PH
    e = np.concatenate([r, f]); v = np.concatenate([np.ones_like(r, bool), np.zeros_like(f, bool)])
    m = (e >= a) & (e < b); o = np.argsort(e[m])
    return e[m][o], v[m][o]

def merge(jobdirs, tend, out="afe_events.txt", trst=3e-6):
    """AFE event file: SPICE edges inside each chunk's nominal range, synthesized steady clock elsewhere."""
    cov = []
    for jd in jobdirs:
        j = json.load(open(f"{jd}/job.json")); z = np.load(f"{jd}/edges.npz")
        a, b = j["nom"]; cov.append((a, b, z))
    cov.sort(key=lambda c: c[0])
    segs = []; t = 0.0; spl = []
    for a, b, z in cov:
        if a > t: segs.append(("syn", t, a))
        segs.append(("spice", a, b, z)); t = b
    segs.append(("syn", t, tend))
    E = []
    for s in segs:
        if s[0] == "syn":
            e, v = synth(s[1], s[2]); keep = np.ones(len(e), bool)
            for pa, pb in PAUSES:          # pause model fitted to SPICE (only for frames not yet simulated)
                if s[1] < pa < s[2]:
                    keep &= ~((e > pa + 1121.3e-9) & (e < pa + 2915e-9))
                    E += [(pa + 1310.7e-9, 1, 1), (pa + 2927.3e-9, 1, 0)]
            E += [(x, 0, int(y)) for x, y in zip(e[keep], v[keep])]
            if s[1] > 0: spl.append(s[1])
        else:
            a, b, z = s[1], s[2], s[3]
            m = (z["ce"] >= a) & (z["ce"] < b); E += [(x, 0, int(y)) for x, y in zip(z["ce"][m], z["cv"][m])]
            m = (z["pe"] >= a) & (z["pe"] < b); E += [(x, 1, int(y)) for x, y in zip(z["pe"][m], z["pv"][m])]
            spl.append(a)
    E.append((trst, 2, 1))
    E.sort()
    # sanity: clk must alternate
    last = None; bad = 0
    for x, s, v in E:
        if s == 0:
            if last is not None and v == last: bad += 1
            last = v
    with open(out, "w") as f:
        for x, s, v in E: f.write(f"{int(round(x*1e12))} {s} {v}\n")
    return bad, segs

def gl(tend, tag):
    o = subprocess.run(["vvp", "-n", "tb_full.vvp", f"+tend={int(tend*1e12)}"], capture_output=True, text=True)
    open(f"gl_{tag}.log", "w").write(o.stdout + o.stderr)
    os.replace("lm_events.txt", f"lm_{tag}.txt"); os.replace("full.vcd", f"full_{tag}.vcd")
    return o.stdout

if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "plan":
        kind = sys.argv[2]; lm = sys.argv[3] if len(sys.argv) > 3 else None
        jobs = plan(kind, lm)
        for j in jobs:
            j["dir"] = f"ch/{j['name']}"; j["lm"] = os.path.abspath(lm) if lm else None
            os.makedirs(j["dir"], exist_ok=True); json.dump(j, open(f"{j['dir']}/job.json", "w"))
            print(j["name"], j["frame"], f"nom {j['nom'][0]*1e6:9.2f}-{j['nom'][1]*1e6:9.2f} us  sim {(j['sim'][1]-j['sim'][0])*1e6:7.2f} us")
        print("total sim us", sum(j['sim'][1]-j['sim'][0] for j in jobs)*1e6)
    elif cmd == "run":
        jobs = [json.load(open(f"ch/{n}/job.json")) for n in sys.argv[2:]]
        jobs = [j for j in jobs if not os.path.exists(f"{j['dir']}/edges.npz")]   # resume
        run_all(jobs)
