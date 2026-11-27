"""PVT corner sweep of the transistor-level NFC AFE (nfc_afe_ana; TMVT=1: test mux on vt, buffered) (ngspice, sky130A).  Writes corners.csv / prints a table.
Test A (pause timing): 0.6 V pk at pin, antenna Q=12, shortest ISO pause t1 = 2.06 us.
Test B (sensitivity) : 15 mV pk at pin, 2 us of carrier -> clock must toggle, no false pause.
"""
import subprocess, tempfile, re, os, sys, numpy as np
LIB = os.environ.get("PDK_ROOT", "/foss/pdks") + "/sky130A/libs.tech/ngspice/sky130.lib.spice"
SC = os.environ.get("PDK_ROOT", "/foss/pdks") + "/sky130A/libs.ref/sky130_fd_sc_hd/spice/sky130_fd_sc_hd.spice"
HERE = os.path.dirname(os.path.abspath(__file__))
# model library: the full sky130A ngspice lib by default; MODEL_LIB=/path/{c}.lib.spice for a reduced
# per-corner library (faster), e.g. MODEL_LIB=/home/claude/rev/lib/{c}_tm.lib.spice
def MODELS(c):
    m = os.environ.get("MODEL_LIB")
    if m:
        return f".include {m.format(c=c)}\n.param rx_scale=1 cx_scale=1"
    return f".lib {LIB} {c}"
AFE_FILE = os.path.abspath(os.environ.get("AFE_FILE", f"{HERE}/nfc_afe_ana.spice"))
AFE_NAME = os.environ.get("AFE_NAME", "nfc_afe_ana")
OUT = os.environ.get("OUT", f"{HERE}/corners.csv")
CORNERS = [("tt", 27, 1.80), ("ss", 125, 1.62), ("ss", -40, 1.62), ("ff", -40, 1.98), ("ff", 125, 1.98), ("sf", 27, 1.80), ("fs", 27, 1.80)]
if len(sys.argv) > 1:
    CORNERS = [c for c in CORNERS if c[0] + str(c[1]) in sys.argv[1:]]

def sim(corner, temp, vdd, amp, q, tpause, tstop, pause_at):
    d = tempfile.mkdtemp(dir="/tmp")
    open(f"{d}/.spiceinit", "w").write("set ngbehavior=hsa\nset ng_nomodcheck\nset skywaterpdk\nset num_threads=1\n")
    tb = f"""* corner
{MODELS(corner)}
.include {AFE_FILE}
.option temp={temp}
VDD vdd 0 {vdd}
.param w=8.5199e7 tau={{2*{q}/w}} tp={tpause} t0={pause_at}
Benv env 0 V = {{ (time<t0) ? 1 : (time<t0+tp) ? exp(-(time-t0)/tau) : 1-(1-exp(-tp/tau))*exp(-(time-t0-tp)/tau) }}
Bpin pinx 0 V = {{ {vdd/2} + {amp}*v(env)*sin(w*time) }}
Rpad pinx pad 500
Cpad pad 0 5p
Xafe pad clk pause tmo 0 {"vdd" if os.environ.get("TMVT") else 0} 0 0 0 0 0 0 {"vdd" if os.environ.get("TMVT") else 0} 0 vdd 0 {AFE_NAME}
.tran 0.05n {tstop}
.control
run
wrdata out.txt v(clk) v(pause)
meas tran iavg AVG i(VDD) from=0.3u to={min(pause_at, tstop) - 0.1e-6}
.endc
.end
"""
    open(f"{d}/tb.spice", "w").write(tb)
    o = subprocess.run(["ngspice", "-b", "tb.spice"], cwd=d, capture_output=True, text=True).stdout
    a = np.loadtxt(f"{d}/out.txt"); t = a[:, 0]; clk = a[:, 1] > vdd / 2; p = a[:, 3] > vdd / 2
    i = -float(re.search(r"iavg\s*=\s*(\S+)", o).group(1))
    return t, clk, p, i

def edges(t, b):
    e = np.where(b[1:] != b[:-1])[0]
    return t[e], b[e + 1]

def main():
  rows = []
  for corner, temp, vdd in CORNERS:
      t, clk, p, i = sim(corner, temp, vdd, 0.6, 12, 2.06e-6, 3.4e-6, 1.0e-6)
      ce, _ = edges(t, clk); pe, pv = edges(t, p)
      T0, T1 = 1.0e-6, 3.06e-6
      last = ce[(ce > T0) & (ce < T1)].max()
      first = ce[ce > T1].min()
      on = pe[(pe > T0) & pv][0] if any((pe > T0) & pv) else np.nan
      off = pe[(pe > T1 - 0.06e-6) & ~pv][0] if any((pe > T1 - 0.06e-6) & ~pv) else np.nan
      false_pause = any((pe > 0.3e-6) & (pe < T0))
      t2, clk2, p2, i2 = sim(corner, temp, vdd, 0.015, 12, 1e-6, 1.5e-6, 9e-6)
      ce2, _ = edges(t2, clk2); n15 = int(np.sum(ce2 > 0.5e-6))
      fp2 = bool(p2[t2 > 0.5e-6].any())
      r = dict(corner=corner, temp=temp, vdd=vdd, I_uA=i * 1e6,
               ringdown_us=(last - T0) * 1e6, tmpd_ns=(on - last) * 1e9,
               detect_us=(on - T0) * 1e6, margin_us=(T1 - on) * 1e6,
               release_ns=(off - first) * 1e9, false_pause=false_pause,
               edges_15mV_1us_exp27=n15, false_pause_15mV=fp2)
      rows.append(r)
      print(" ".join(f"{k}={v:.3g}" if isinstance(v, float) else f"{k}={v}" for k, v in r.items()), flush=True)
  import csv
  with open(OUT, "w", newline="") as f:
      w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)


if __name__ == "__main__":
    main()
