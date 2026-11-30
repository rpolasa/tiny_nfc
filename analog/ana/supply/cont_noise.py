"""FMEA X1: continuous-clock mode (CLK_SRC = 1). The digital core keeps switching at 13.56 MHz from the clk pin
during reader pauses (in carrier mode it stops with the carrier). Same supply model as supply.py (2 nH + 1.8 ohm
per rail, 25 pF decap), digital load driven by an independent clock (13.56 MHz + 300 ppm, random phase) that runs
through the pause. Both macros (nfc_afe_ana v4 schematic, nfc_envpd schematic) on the on-chip rails.
Checks per case: MPD and envelope (adaptive) detect the ISO pause, no false pause before it.
Usage: python3 cont_noise.py   (MODEL_LIB as in supply.py; ENV_FILE overrides the envelope netlist)"""
import os, sys, json, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import supply as S
ENVF = os.path.abspath(os.environ.get("ENV_FILE", f"{S.HERE}/../nfc_envpd.spice"))
def case(key, amp, csw):
    c, T, V = S.CORN[key]
    t0, tp = 4.0e-6, 2.06e-6
    net = S.hdr(c, T) + f".include {ENVF}\n" + S.rails(V, V, csw=csw).replace("Xd1 clk d1", "Xd1 dclk d1") + f"""
Vdclk dclk vsi PULSE(0 {V} 13n 0.2n 0.2n {0.5/13.564e6 - 0.2e-9} {1/13.564e6})
Xafe pad clk pmp tmo tmx vsi vsi vsi vsi vsi vsi vsi vsi vsi vdi vsi nfc_afe_ana
Xenv pad penv tmx tmo vsi vsi vsi vsi vsi vsi vdi vsi vsi vdi vsi nfc_envpd
Rpad pinx pad 500
Cpad pad 0 5p
.param tau={{2*12/{S.W}}}
Benv env 0 V = {{ (time<{t0}) ? 1 : (time<{t0+tp}) ? exp(-(time-{t0})/tau) : 1-(1-exp(-{tp}/tau))*exp(-(time-{t0+tp})/tau) }}
Bpin pinx 0 V = {{ {V/2} + {amp}*v(env)*sin({S.W}*time) }}
"""
    t, a, _ = S.run(net, ["v(clk,vsi)", "v(pmp,vsi)", "v(penv,vsi)", "v(vdi,vsi)"], f"{t0 + tp + 1e-6}")
    r = dict(corner=key, amp=amp, csw_pF=csw * 1e12)
    m = (t > 1e-6) & (t < t0)
    r["vdd_ripple_mVpp"] = float((a[m, 3].max() - a[m, 3].min()) * 1e3)
    for nm, k in (("mp", 1), ("env", 2)):
        pe, pv = S.edges(t, a[:, k], V / 2)
        on = pe[(pe > t0) & pv]
        r[f"{nm}_false"] = bool(any((pe > 3e-6) & (pe < t0) & pv)) or bool((a[(t > 3e-6) & (t < t0), k] > V / 2).any())
        r[f"{nm}_margin_us"] = round(float(t0 + tp - on[0]) * 1e6, 3) if len(on) else None
    ce, _ = S.edges(t, a[:, 0], V / 2)
    r["clk_edges_in_pause_after_1p6us"] = int(np.sum((ce > t0 + 1.6e-6) & (ce < t0 + tp)))
    print(json.dumps(r), flush=True)
    return r
if __name__ == "__main__":
    cases = os.environ.get("CASES", "tt27:0.6,tt27:0.05,ff-40:0.6,ff-40:0.05")
    rows = [case(k, float(a), 9e-12) for k, a in (x.split(":") for x in cases.split(","))]
    json.dump(rows, open(os.path.join(S.HERE, "cont_noise_results.json"), "w"), indent=1)
