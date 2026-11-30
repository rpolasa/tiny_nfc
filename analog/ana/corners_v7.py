"""v7 AFE PVT/amplitude sweep (ngspice, sky130A): nfc_afe_ana (macro v4, missing-pulse detector) and
nfc_envpd (v7 envelope detector) sharing rf_in, as on the chip.
Test A: pause timing at amplitude A (pk at the pin, 500 ohm / 5 pF pad), antenna Q, shortest ISO pause 2.06 us.
  For each detector: detect delay after pause start, margin = pause end - detect, release after first new edge,
  false pause before the pause.  thr_ext=0 (internal threshold) unless EXT=<volts> (ua[1] driven by a DC source).
Test B: no-pause carrier at A for 4 us -> no false pause on either detector after settling (1 us).
Usage: python3 corners_v7.py [corner tags e.g. tt27 ss-40] ; env AMPS=0.6,0.1 Q=12 EXT=0.55 OUT=file.csv
"""
import subprocess, tempfile, re, os, sys, numpy as np, csv
HERE = os.path.dirname(os.path.abspath(__file__))
MODEL_LIB = os.environ.get("MODEL_LIB", "/home/claude/pdk/san/models/red_{c}.lib.spice")   # "" = full PDK lib
PDKLIB = os.environ.get("PDK_ROOT", "/foss/pdks") + "/sky130A/libs.tech/ngspice/sky130.lib.spice"
ENV_NAME = os.environ.get("ENV_NAME", "nfc_envpd_pexw" if "pexw" in os.environ.get("ENV_FILE", "") else "nfc_envpd")
AFE_FILE = os.path.abspath(os.environ.get("AFE_FILE", f"{HERE}/nfc_afe_ana.spice"))      # macro v4 (unchanged)
ENV_FILE = os.path.abspath(os.environ.get("ENV_FILE", f"{HERE}/nfc_envpd.spice"))        # v7 envelope detector macro
OUT = os.environ.get("OUT", f"{HERE}/corners_v7.csv")
CORNERS = [("tt", 27, 1.80), ("ss", 125, 1.62), ("ss", -40, 1.62), ("ff", -40, 1.98), ("ff", 125, 1.98), ("sf", 27, 1.80), ("fs", 27, 1.80)]
if len(sys.argv) > 1:
    CORNERS = [c for c in CORNERS if c[0] + str(c[1]) in sys.argv[1:]]
AMPS = [float(a) for a in os.environ.get("AMPS", "0.6,0.3,0.1,0.05,0.03,0.015").split(",")]
Q = float(os.environ.get("Q", "12"))
EXT = os.environ.get("EXT")
MODE = os.environ.get("MODE", "ad")   # ad = adaptive (internal), fl = fixed low, fh = fixed high, ext = adaptive with ua[1] reference
TP = float(os.environ.get("TP", "2.06e-6"))
PEX = "pexw" in ENV_NAME
T0 = float(os.environ.get("T0", "12e-6" if PEX else "1.5e-6"))   # pause start; the threshold taps start from .ic values measured in a 1 us pre-run (field-on to first
              # command is >= 5 ms in ISO 14443-3, so the 3 us averaging RC is always settled in use).
              # Post-layout (pexw) netlists have no internal node names: no .ic, the taps settle for 12 us instead.

def sim(corner, temp, vdd, amp, tstop, pause, ic=""):
    P = "xenv.x1." if "pexw" in ENV_NAME else "xenv."
    d = tempfile.mkdtemp(dir="/tmp")
    open(f"{d}/.spiceinit", "w").write("set ngbehavior=hsa\nset ng_nomodcheck\nset skywaterpdk\nset num_threads=1\n")
    sel = ["0"] * 11
    ext_src = f"VEXT tmo 0 {EXT}" if EXT else ""
    tb = f"""* v7 corner
{(".include " + MODEL_LIB.format(c=corner)) if MODEL_LIB else (".lib " + PDKLIB + " " + corner)}
.include {AFE_FILE}
.include {ENV_FILE}
.option temp={temp}
.option method=gear
VDD vdd 0 {vdd}
.param w=8.5199e7 tau={{2*{Q}/w}} tp={TP} t0={T0 if pause else 1}
Benv envm 0 V = {{ (time<t0) ? 1 : (time<t0+tp) ? exp(-(time-t0)/tau) : 1-(1-exp(-tp/tau))*exp(-(time-t0-tp)/tau) }}
Bpin pinx 0 V = {{ {vdd/2} + {amp}*v(envm)*sin(w*time) }}
Rpad pinx pad 500
Cpad pad 0 5p
{ext_src}
{ic}
Xafe pad clk pmp tmo tmx 0 0 0 0 0 0 0 0 0 vdd 0 nfc_afe_ana
Xenv pad penv tmx tmo 0 0 0 0 0 {"vdd" if EXT else "0"} {"vdd" if MODE in ("ad", "ext") else "0"} {"vdd" if MODE == "fl" else "0"} {"vdd" if MODE == "fh" else "0"} vdd 0 {ENV_NAME}
.tran 0.05n {tstop}
.control
run
wrdata out.txt v(clk) v(pmp) v(penv){'' if PEX else ' v(' + P + 'env) v(' + P + 'thr) v(' + P + 'vz) v(' + P + 'dref) v(' + P + 'vzl)'}
meas tran iavg AVG i(VDD) from={T0 - 0.9e-6} to={min(T0, tstop) - 0.05e-6}
.endc
.end
"""
    open(f"{d}/tb.spice", "w").write(tb)
    o = subprocess.run(["ngspice", "-b", "tb.spice"], cwd=d, capture_output=True, text=True).stdout
    if not os.path.exists(f"{d}/out.txt"):
        # convergence fallback (seen once post-layout at ss -40 C): looser tolerances, same circuit
        open(f"{d}/first_try.log", "w").write(o)
        open(f"{d}/tb.spice", "w").write(tb.replace(".option method=gear", ".option method=gear reltol=2e-3 vntol=1e-5 abstol=1e-11 itl4=100", 1))
        r = subprocess.run(["ngspice", "-b", "tb.spice"], cwd=d, capture_output=True, text=True)
        o = r.stdout
        if not os.path.exists(f"{d}/out.txt"):
            sys.stderr.write(f"SIM FAILED {corner} {temp} {amp} in {d}:\n" + (o + r.stderr)[-3000:] + "\n")
            raise RuntimeError(f"ngspice failed twice, netlist kept in {d}")
        print(f"note: {corner} {temp} C {amp} V needed the reltol=2e-3 fallback", file=sys.stderr, flush=True)
    a = np.loadtxt(f"{d}/out.txt")
    t = a[:, 0]
    m = re.search(r"iavg\s*=\s*(\S+)", o)
    return t, a[:, 1] > vdd / 2, a[:, 3] > vdd / 2, a[:, 5] > vdd / 2, a, (-float(m.group(1)) if m else float("nan"))

def edges(t, b):
    e = np.where(b[1:] != b[:-1])[0]
    return t[e], b[e + 1]

def judge(t, clk, p, T1, settle=0.6e-6):
    pe, pv = edges(t, p)
    fp = bool(any((pe > settle) & (pe < T0) & pv)) or bool(p[(t > settle) & (t < T0)].any())
    on = pe[(pe > T0) & pv]
    on = on[0] if len(on) else np.nan
    off = pe[(pe > T1 - 0.1e-6) & ~pv]
    off = off[0] if len(off) else np.nan
    ce, _ = edges(t, clk)
    first = ce[ce > T1]
    first = first.min() if len(first) else np.nan
    return fp, (on - T0) * 1e6, (T1 - on) * 1e6, (off - T1) * 1e9, (off - first) * 1e9

def main():
    rows = []
    for corner, temp, vdd in CORNERS:
        for amp in AMPS:
            T1 = T0 + TP
            if PEX:
                ic = ""
            else:
              t, clk, pmp, penv, a, i = sim(corner, temp, vdd, amp, 1.0e-6, False)
              sl = t > 0.5e-6
              dref, vzl = float(np.mean(a[sl, 13])), float(np.mean(a[sl, 15]))
              pfx = "xenv."
              ic = (f".ic v({pfx}thh)={vzl + 0.6 * (dref - vzl):.4f} v({pfx}thl)={vzl + 0.4 * (dref - vzl):.4f}")
            t, clk, pmp, penv, a, i = sim(corner, temp, vdd, amp, T1 + 1.0e-6, True, ic)
            r = dict(corner=corner, temp=temp, vdd=vdd, amp=amp, Q=Q, mode=MODE, ext=EXT or "", I_uA=round(i * 1e6, 2))
            for nm, p in (("mp", pmp), ("env", penv)):
                fp, det, mar, rel_pe, rel_ce = judge(t, clk, p, T1, settle=max(0.6e-6, T0 - 3e-6))
                r.update({f"{nm}_false": fp, f"{nm}_detect_us": round(det, 3), f"{nm}_margin_us": round(mar, 3),
                          f"{nm}_release_after_pause_end_ns": round(rel_pe, 1), f"{nm}_release_after_first_edge_ns": round(rel_ce, 1)})
            sl = (t > 0.6e-6) & (t < T0)
            if not PEX:
              r.update(env_minus_vz_mV=round(1e3 * float(np.mean(a[sl, 7] - a[sl, 11])), 1),
                     thr_minus_vz_mV=round(1e3 * float(np.mean(a[sl, 9] - a[sl, 11])), 1),
                     env_ripple_min_minus_thr_mV=round(1e3 * float(np.min(a[sl, 7] - a[sl, 9])), 1),
                       clk_edges_per_us=round(float(np.sum(np.diff(clk[sl].astype(int)) != 0)) / 1.0, 1))
            rows.append(r)
            print(" ".join(f"{k}={v}" for k, v in r.items()), flush=True)
            with open(OUT, "w", newline="") as f:      # rewritten after every point: a later crash keeps the results
                w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)

if __name__ == "__main__":
    main()
