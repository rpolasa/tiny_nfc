"""Monte Carlo (per-instance device mismatch, sky130 mc_mm_switch=1) of nfc_envpd (v7 envelope detector).
Per sample, no carrier (rf_in at VDD/2):
  m0_mV    = v(env) - v(thl) with the internal adaptive threshold (no-pause state): > comparator offset -> no false pause
  m0f_mV   = v(env) - v(f30) (fixed-low detect tap)
  off_mV   = comparator trip offset: slow transient ramp of the external reference (thr_ext=1, hysteresis loop
             active as on silicon); off = v(thl) - v(env) when pause_env rises (positive = thl must exceed env)
  margin_mV = m0_mV + off_mV (adaptive): must be > 0 for no false pause at zero field (the fixed-threshold
             margin is negative by design: fixed thresholds declare 'no carrier' at zero field)
Usage: python3 mc_envpd.py <corner> <temp> <vdd> <n> <seed0> <out.csv>"""
import os, sys, re, csv, subprocess, tempfile, numpy as np
from multiprocessing import Pool
ENV = os.environ.get("ENV_FILE", os.path.join(os.path.dirname(os.path.abspath(__file__)), "../nfc_envpd.spice"))
LIB = os.environ.get("MM_LIB", "/home/claude/pdk/san/models/red_{c}_mm.lib.spice")
def run(d, seed, body):
    open(f"{d}/.spiceinit", "w").write("set ngbehavior=hsa\nset ng_nomodcheck\nset skywaterpdk\nset num_threads=1\n")
    open(f"{d}/tb.spice", "w").write(body.replace("* mc\n", f"* mc\n.option seed={seed}\n", 1))
    return subprocess.run(["ngspice", "-b", "tb.spice"], cwd=d, capture_output=True, text=True).stdout
def sample(args):
    c, temp, vdd, seed = args
    d = tempfile.mkdtemp(dir="/tmp", prefix="mce_")
    head = f"* mc\n.include {LIB.format(c=c)}\n.include {ENV}\n.option temp={temp}\nVDD vdd 0 {vdd}\nVrf rf 0 {vdd/2}\n"
    o = run(d, seed, head + """Xe rf pe tmx 0 0 0 0 0 0 0 vdd 0 0 vdd 0 nfc_envpd
.control
op
print v(xe.env)-v(xe.thl) v(xe.env)-v(xe.f30) v(xe.env)-v(xe.vz) v(pe)
.endc
.end
""")
    g = lambda k: float(re.search(r"^" + re.escape(k) + r"\s*=\s*(\S+)", o, re.M).group(1))
    r = dict(seed=seed, m0_mV=g("v(xe.env)-v(xe.thl)") * 1e3, m0f_mV=g("v(xe.env)-v(xe.f30)") * 1e3,
             env_vz_mV=g("v(xe.env)-v(xe.vz)") * 1e3, pe_dc=g("v(pe)"))
    # comparator trip offset: slow ramp of the external reference (transient, so the hysteresis loop
    # regenerates as on silicon); off = v(thl) - v(env) at the moment pause_env rises (> 0: thl must exceed env)
    o = run(d, seed, head + """Vext ext 0 PWL(0 0.25 1u 0.25 41u 0.75)
Xe rf pe tmx ext 0 0 0 0 0 vdd vdd 0 0 vdd 0 nfc_envpd
.tran 20n 41u
.control
run
wrdata tr.txt v(xe.thl) v(xe.env) v(pe)
.endc
.end
""")
    a = np.loadtxt(f"{d}/tr.txt")
    t, thl, env, pe = a[:, 0], a[:, 1], a[:, 3], a[:, 5]
    m = (t > 2e-6) & (pe > vdd / 2)
    k = np.argmax(m) if m.any() else None
    r["off_mV"] = (thl[k] - env[k]) * 1e3 if k is not None and k > 0 else float("nan")
    r["margin_ad_mV"] = r["m0_mV"] + r["off_mV"]; r["margin_fl_mV"] = r["m0f_mV"] + r["off_mV"]
    return r
if __name__ == "__main__":
    c, temp, vdd, n, s0, out = sys.argv[1], float(sys.argv[2]), float(sys.argv[3]), int(sys.argv[4]), int(sys.argv[5]), sys.argv[6]
    with Pool(int(os.environ.get("NPROC", "1"))) as p:
        rows = p.map(sample, [(c, temp, vdd, s0 + i) for i in range(n)])
    with open(out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    for k in rows[0]:
        if k == "seed": continue
        v = np.array([x[k] for x in rows], float)
        print(f"{k:14s} mean {np.nanmean(v):8.2f} sd {np.nanstd(v):7.2f} min {np.nanmin(v):8.2f} max {np.nanmax(v):8.2f} mean-4.5sd {np.nanmean(v)-4.5*np.nanstd(v):8.2f}")
