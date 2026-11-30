import sys, os, numpy as np
sys.path.insert(0, "/home/claude/v7/analog/ana"); os.environ.setdefault("MODE", "ad")
sys.argv = ["x", "tt27"]
import corners_v7 as C
corner, temp, vdd, amp = "tt", 27, 1.8, 0.6
t, clk, pmp, penv, a, i = C.sim(corner, temp, vdd, amp, 1.0e-6, False)
sl = t > 0.5e-6
dref, vzl = float(np.mean(a[sl, 13])), float(np.mean(a[sl, 15]))
ic = f".ic v(xenv.thh)={vzl + 0.6 * (dref - vzl):.4f} v(xenv.thl)={vzl + 0.4 * (dref - vzl):.4f}"
T1 = C.T0 + C.TP
t, clk, pmp, penv, a, i = C.sim(corner, temp, vdd, amp, T1 + 1.0e-6, True, ic)
np.save("/tmp/img/wave_tt06.npy", a); print("ok", a.shape, C.T0, C.TP)
