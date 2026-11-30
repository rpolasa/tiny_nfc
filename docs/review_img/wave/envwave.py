#!/usr/bin/env python3
"""Envelope-detector internal waveforms (schematic, both macros on rf_in, same bench as corners_v7.py).
Usage: python3 envwave.py <corner> <temp> <vdd> <amp> <out.npy>"""
import sys, os, subprocess, tempfile, numpy as np
sys.path.insert(0, "/home/claude/v7/analog/ana"); sys.argv_saved = sys.argv; sys.argv = ["x"]
import corners_v7 as C
corner, temp, vdd, amp, out = sys.argv_saved[1], float(sys.argv_saved[2]), float(sys.argv_saved[3]), float(sys.argv_saved[4]), sys.argv_saved[5]
# 1) settle run to get the divider .ic (as corners_v7)
t, clk, pmp, penv, a, i = C.sim(corner, int(temp), vdd, amp, 1.0e-6, False)
sl = t > 0.5e-6
dref, vzl = float(np.mean(a[sl, 13])), float(np.mean(a[sl, 15]))
ic = f".ic v(xenv.thh)={vzl + 0.6 * (dref - vzl):.4f} v(xenv.thl)={vzl + 0.4 * (dref - vzl):.4f}"
T0, TP = C.T0, C.TP
probes = ["v(pad)", "v(xenv.inp)", "v(xenv.env)", "v(xenv.vz)", "v(xenv.vzl)", "v(xenv.thh)", "v(xenv.thl)", "v(xenv.thr)",
          "v(xenv.ecmp)", "v(xenv.eo)", "v(xenv.pz)", "v(penv)", "v(clk)", "v(pmp)"]
d = tempfile.mkdtemp(dir="/tmp")
open(f"{d}/.spiceinit", "w").write("set ngbehavior=hsa\nset ng_nomodcheck\nset skywaterpdk\nset num_threads=1\n")
tb = f"""* env internal waves
.include {C.MODEL_LIB.format(c=corner)}
.include {C.AFE_FILE}
.include {C.ENV_FILE}
.option temp={temp}
.option method=gear
VDD vdd 0 {vdd}
.param w=8.5199e7 tau={{2*{C.Q}/w}} tp={TP} t0={T0}
Benv envm 0 V = {{ (time<t0) ? 1 : (time<t0+tp) ? exp(-(time-t0)/tau) : 1-(1-exp(-tp/tau))*exp(-(time-t0-tp)/tau) }}
Bpin pinx 0 V = {{ {vdd/2} + {amp}*v(envm)*sin(w*time) }}
Rpad pinx pad 500
Cpad pad 0 5p
{ic}
Xafe pad clk pmp tmo tmx 0 0 0 0 0 0 0 0 0 vdd 0 nfc_afe_ana
Xenv pad penv tmx tmo 0 0 0 0 0 0 vdd 0 0 vdd 0 nfc_envpd
.tran 0.05n {T0 + TP + 1.2e-6}
.control
run
wrdata out.txt {' '.join(probes)}
.endc
.end
"""
open(f"{d}/tb.spice", "w").write(tb)
subprocess.run(["ngspice", "-b", "tb.spice"], cwd=d, capture_output=True, text=True)
a = np.loadtxt(f"{d}/out.txt"); np.save(out, a); print("ok", a.shape, T0, TP)
