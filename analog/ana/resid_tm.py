"""Residual-field pause test for nfc_afe_ana (ngspice, sky130A).

Same stimulus as corners_tm.py Test A (0.6 V pk at the pin source, antenna Q = 12, shortest ISO pause
t1 = 2.06 us), but during the pause the carrier decays to a FLOOR amplitude instead of to 0, i.e. the
reader's residual field. Reports per corner and floor: does PAUSE assert, when, the margin before the
carrier returns, and how many clock edges the residual still produces in the second half of the pause.

  python3 resid_tm.py                      # tt27 ss-40 ff-40 ss125, floors 0..55 mV
  python3 resid_tm.py tt27 fs27            # chosen corners
  FLOORS_MV="0 10 20" python3 resid_tm.py  # chosen floors (mV pk at the pin source)
  QR=25 TP_US=2.88 FLOORS_MV=0 python3 resid_tm.py tt27   # RC522-like slow ring-down (antenna Q 25, ModWidth 26h)
  AMP=0.2 QR=30 TP_US=2.88 FLOORS_PCT="0 2 4" python3 resid_tm.py tt27   # weaker pin amplitude (bigger tap ratio)
Writes resid.csv (OUT=... to change).
"""
import os, sys, re, subprocess, tempfile, numpy as np
import corners_tm as C

AMP = float(os.environ.get("AMP", "0.6"))                 # carrier V pk at the pin source
Q, T0 = 12, 1.0e-6
TP = float(os.environ.get("TP_US", "2.06")) * 1e-6       # reader pause length (RC522: (ModWidth+1)/fc)
QR = float(os.environ.get("QR", "0"))                     # reader antenna envelope Q (0 = ideal, instant off)
if abs(QR - Q) < 1e-3: QR += 1e-3
TSTOP = T0 + TP + 0.6e-6
T1 = T0 + TP
FLOORS = [float(x) * 1e-3 for x in os.environ.get("FLOORS_MV", "0 4 8 12 18 27 40 55").split()]
if os.environ.get("FLOORS_PCT"):                          # floors as % of AMP (overrides FLOORS_MV)
    FLOORS = [float(x) / 100 * AMP for x in os.environ["FLOORS_PCT"].split()]
CORNERS = C.CORNERS if len(sys.argv) > 1 else [c for c in C.CORNERS if c[0] + str(c[1]) in ("tt27", "ss-40", "ff-40", "ss125")]
OUT = os.environ.get("OUT", os.path.join(C.HERE, "resid.csv"))


# Pause envelope at the tag pin: reader field decays with taur (its antenna Q) and the tag tank
# (Q, tau) filters it again -> e(x) = (taur e^-x/taur - tau e^-x/tau) / (taur - tau); QR = 0 -> tag tank only.
# A residual floor rres stays under it. Recovery: tag tank from the level reached at the end of the pause.
DEC = "exp(-({x})/tau)" if QR == 0 else "(taur*exp(-({x})/taur)-tau*exp(-({x})/tau))/(taur-tau)"
ENV = (f".param elow={{rres+(1-rres)*{DEC.format(x='tp')}}}\n"
       f"Benv env 0 V = {{ (time<t0) ? 1 : (time<t0+tp) ? rres+(1-rres)*{DEC.format(x='time-t0')} : "
       f"1-(1-elow)*exp(-(time-t0-tp)/tau) }}")


def sim(corner, temp, vdd, floor):
    d = tempfile.mkdtemp(dir="/tmp")
    open(f"{d}/.spiceinit", "w").write("set ngbehavior=hsa\nset ng_nomodcheck\nset skywaterpdk\nset num_threads=1\n")
    tb = f"""* residual pause {corner} {temp} {vdd} floor={floor}
{C.MODELS(corner)}
.include {C.AFE_FILE}
.option temp={temp}
VDD vdd 0 {vdd}
.param w=8.5199e7 tau={{2*{Q}/w}} taur={{2*{QR}/w}} tp={TP} t0={T0} rres={floor / AMP}
{ENV}
Bpin pinx 0 V = {{ {vdd / 2} + {AMP}*v(env)*sin(w*time) }}
Rpad pinx pad 500
Cpad pad 0 5p
Xafe pad clk pause tmo 0 0 0 0 0 0 0 0 0 0 vdd 0 {C.AFE_NAME}
.tran 0.05n {TSTOP}
.control
run
wrdata out.txt v(clk) v(pause)
.endc
.end
"""
    open(f"{d}/tb.spice", "w").write(tb)
    subprocess.run(["ngspice", "-b", "tb.spice"], cwd=d, capture_output=True, text=True)
    a = np.loadtxt(f"{d}/out.txt")
    return a[:, 0], a[:, 1] > vdd / 2, a[:, 3] > vdd / 2


def main():
    rows = []
    for corner, temp, vdd in CORNERS:
        for fl in FLOORS:
            t, clk, p = sim(corner, temp, vdd, fl)
            ce, _ = C.edges(t, clk)
            pe, pv = C.edges(t, p)
            rise = pe[(pe > T0) & (pe < T1 + 0.3e-6) & pv]
            on = rise[0] if len(rise) else np.nan
            r = dict(corner=corner, temp=temp, vdd=vdd, amp=AMP, QR=QR, tp_us=TP * 1e6, floor_mV=fl * 1e3, floor_pct=100 * fl / AMP,
                     pause_seen=bool(len(rise)) and on < T1,
                     detect_us=(on - T0) * 1e6, margin_us=(T1 - on) * 1e6,
                     clk_edges_late_pause=int(np.sum((ce > T0 + TP / 2) & (ce < T1))),
                     false_pause=bool(np.any((pe > 0.3e-6) & (pe < T0))))
            rows.append(r)
            print(" ".join(f"{k}={v:.3g}" if isinstance(v, float) else f"{k}={v}" for k, v in r.items()), flush=True)
    import csv
    with open(OUT, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)


if __name__ == "__main__":
    main()
