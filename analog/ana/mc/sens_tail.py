"""Sensitivity tail at tt 27 C / 1.8 V: seeded mismatch samples, ramp 0 -> 20 mV pk over 6 us
(same as mc.py); samples that do not clock continuously by 20 mV get a second ramp 0 -> 100 mV over 8 us."""
import os, sys, csv, subprocess, tempfile, numpy as np
from multiprocessing import Pool
import mc
T = 1/13.56e6
def ramp(d, seed, amp, dur, c="tt", temp=27, vdd=1.8):
    mc.run(d, seed, mc.head(c, temp, vdd) + f"""Benv env 0 V = {{ (time<1u) ? 0 : (time-1u)/{dur}u*{amp} }}
Bpin pinx 0 V = {{ {vdd/2} + v(env)*sin(8.5199e7*time) }}
Rpad pinx pad 500
Cpad pad 0 5p
Xafe pad clk pause tmo 0 0 0 0 0 0 0 0 0 0 vdd 0 nfc_afe_ana
.tran 0.05n {dur+1}u
.control
run
wrdata out.txt v(clk)
.endc
.end
""")
    a = np.loadtxt(f"{d}/out.txt"); t = a[:, 0]; clk = a[:, 1] > vdd/2
    e = np.where(clk[1:] != clk[:-1])[0]; cr = t[e][clk[e + 1]]
    if len(cr) > 5 and cr[-1] > (dur + 0.9)*1e-6:
        g = np.diff(cr); bad = np.where(g > 1.5*T)[0]
        ts = cr[bad[-1] + 1] if len(bad) else cr[0]
        return (ts - 1e-6)/(dur*1e-6)*amp*1e3
    return None
def one(seed):
    d = tempfile.mkdtemp(dir="/tmp", prefix="st_")
    s = ramp(d, seed, 0.02, 6)
    s2 = ramp(d, seed, 0.1, 8) if s is None else None
    subprocess.run(["rm", "-rf", d])
    return dict(seed=seed, sens20=s if s is not None else "", sens100=s2 if s2 is not None else ("" if s is not None else ">100"))
if __name__ == "__main__":
    n, s0, out = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
    with open(out, "w", newline="") as f, Pool(2) as p:
        w = csv.DictWriter(f, fieldnames=["seed", "sens20", "sens100"]); w.writeheader()
        for r in p.imap_unordered(one, range(s0, s0 + n)):
            w.writerow(r); f.flush(); print(r, flush=True)
