"""Monte Carlo (per-instance device mismatch, sky130 mc_mm_switch=1) of nfc_afe_ana.
Per sample: DC (supply current, preamp output offset, test-mux buffer offset at 0.9 V),
pause test (0.6 V pk at the pin, antenna Q=12, shortest ISO pause 2.06 us) and a sensitivity ramp
(carrier amplitude 0 -> 20 mV pk over 6 us; threshold = amplitude where continuous clocking starts).
Usage: python3 mc.py <corner> <temp> <vdd> <n> <seed0> <out.csv>"""
import os, sys, re, csv, subprocess, tempfile, numpy as np
from multiprocessing import Pool
AFE = os.environ.get("AFE_FILE", "/home/claude/gh_tiny_nfc/analog/ana/nfc_afe_ana.spice")
LIB = os.environ.get("MM_LIB", "/home/claude/rev/lib/{c}_mm.lib.spice")
W = 2 * np.pi * 13.56e6; T = 1 / 13.56e6

def run(d, seed, body):
    # the mismatch draw is fixed per sample with .option seed (set rndseed in .spiceinit is ignored)
    open(f"{d}/.spiceinit", "w").write("set ngbehavior=hsa\nset ng_nomodcheck\nset skywaterpdk\nset num_threads=1\n")
    open(f"{d}/tb.spice", "w").write(body.replace("* mc\n", f"* mc\n.option seed={seed}\n", 1))
    return subprocess.run(["ngspice", "-b", "tb.spice"], cwd=d, capture_output=True, text=True).stdout

def head(c, temp, vdd):
    return f"""* mc
.include {LIB.format(c=c)}
.param rx_scale=1 cx_scale=1
.include {AFE}
.option temp={temp}
VDD vdd 0 {vdd}
"""

def edges(t, b):
    e = np.where(b[1:] != b[:-1])[0]; return t[e], b[e + 1]

def sample(args):
    c, temp, vdd, seed = args
    d = tempfile.mkdtemp(dir="/tmp", prefix="mc_")
    r = dict(seed=seed)
    # ---- DC
    o = run(d, seed, head(c, temp, vdd) + f"""Vrf rf 0 {vdd/2}
Vx ext 0 0.9
Xa rf clk pz tmo ext 0 0 0 0 0 0 vdd vdd 0 vdd 0 nfc_afe_ana
Rl tmo 0 10meg
.control
op
print i(VDD) v(xa.a2p)-v(xa.a2n) v(tmo)-0.9 v(xa.nb)
.endc
.end
""")
    g = lambda k: float(re.search(r"^" + re.escape(k) + r"\s*=\s*(\S+)", o, re.M).group(1))
    r["Ion_uA"], r["a2_off_mV"] = -g("i(vdd)")*1e6, g("v(xa.a2p)-v(xa.a2n)")*1e3
    r["buf_off_mV"], r["nb_V"] = g("v(tmo)-0.9")*1e3, g("v(xa.nb)")
    # ---- pause test (same stimulus as corners_tm.py test A)
    q, tp, t0 = 12, 2.06e-6, 1.0e-6
    o = run(d, seed, head(c, temp, vdd) + f""".param w=8.5199e7 tau={{2*{q}/w}} tp={tp} t0={t0}
Benv env 0 V = {{ (time<t0) ? 1 : (time<t0+tp) ? exp(-(time-t0)/tau) : 1-(1-exp(-tp/tau))*exp(-(time-t0-tp)/tau) }}
Bpin pinx 0 V = {{ {vdd/2} + 0.6*v(env)*sin(w*time) }}
Rpad pinx pad 500
Cpad pad 0 5p
Xafe pad clk pause tmo 0 0 0 0 0 0 0 0 0 0 vdd 0 nfc_afe_ana
.tran 0.05n 3.4u
.control
run
wrdata out.txt v(clk) v(pause)
meas tran iavg AVG i(VDD) from=0.3u to=0.9u
.endc
.end
""")
    a = np.loadtxt(f"{d}/out.txt"); t = a[:, 0]; clk = a[:, 1] > vdd/2; p = a[:, 3] > vdd/2
    ce, _ = edges(t, clk); pe, pv = edges(t, p)
    T1 = t0 + tp
    on = pe[(pe > t0) & pv]; first = ce[ce > T1]; off = pe[(pe > T1 - 0.06e-6) & ~pv]
    r["I_uA"] = -float(re.search(r"iavg\s*=\s*(\S+)", o).group(1))*1e6
    r["margin_us"] = (T1 - on[0])*1e6 if len(on) else -9
    r["release_ns"] = (off[0] - first.min())*1e9 if len(off) and len(first) else 999
    r["false_pause"] = bool(any((pe > 0.3e-6) & (pe < t0) & pv))
    # ---- sensitivity ramp: 0 for 1 us, then 0 -> 20 mV pk over 6 us
    o = run(d, seed, head(c, temp, vdd) + f"""Benv env 0 V = {{ (time<1u) ? 0 : (time-1u)/6u*0.02 }}
Bpin pinx 0 V = {{ {vdd/2} + v(env)*sin(8.5199e7*time) }}
Rpad pinx pad 500
Cpad pad 0 5p
Xafe pad clk pause tmo 0 0 0 0 0 0 0 0 0 0 vdd 0 nfc_afe_ana
.tran 0.05n 7u
.control
run
wrdata out.txt v(clk)
.endc
.end
""")
    a = np.loadtxt(f"{d}/out.txt"); t = a[:, 0]; clk = a[:, 1] > vdd/2
    ce, cv = edges(t, clk); cr = ce[cv]
    thr = 99.0
    if len(cr) > 5 and cr[-1] > 6.9e-6:
        g = np.diff(cr); bad = np.where(g > 1.5*T)[0]
        ts = cr[bad[-1] + 1] if len(bad) else cr[0]
        thr = (ts - 1e-6)/6e-6*20.0
    r["sens_mV"] = thr
    subprocess.run(["rm", "-rf", d])
    return r

if __name__ == "__main__":
    c, temp, vdd, n, s0, out = sys.argv[1], float(sys.argv[2]), float(sys.argv[3]), int(sys.argv[4]), int(sys.argv[5]), sys.argv[6]
    done = set()
    if os.path.exists(out):
        done = {int(x["seed"]) for x in csv.DictReader(open(out))}
    todo = [(c, temp, vdd, s) for s in range(s0, s0 + n) if s not in done]
    keys = ["seed", "Ion_uA", "a2_off_mV", "buf_off_mV", "nb_V", "I_uA", "margin_us", "release_ns", "false_pause", "sens_mV"]
    new = not os.path.exists(out)
    with open(out, "a", newline="") as f, Pool(int(os.environ.get("NPROC", "2"))) as p:
        w = csv.DictWriter(f, fieldnames=keys)
        if new: w.writeheader()
        for r in p.imap_unordered(sample, todo):
            w.writerow(r); f.flush(); print(r, flush=True)
