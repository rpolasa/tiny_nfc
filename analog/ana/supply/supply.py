"""Supply-integrity checks for nfc_afe_ana on the shared TT VDPWR/VGND rails (ngspice, sky130A).

The analog macro and the digital core share VDPWR/VGND inside the tile.  Supply model per rail:
ideal board supply -> L_pkg (bond wire + pin) -> R (TT power gate ~0.77 ohm + tile PDN) -> on-chip node,
with the tile's decap cells (3665 x decap_3 ~ 25 pF, ESR 1 ohm) on the on-chip node.
The digital core is modelled as a buffer driven by clk_out (13.56 MHz) switching C_SW
(P = C V^2 f -> 0.56 mW signoff power at 20 MHz gives C_SW ~ 9 pF; 27 pF = 3x pessimistic).
The RF source is referenced to the board ground, not the on-chip VSS (so VSS bounce appears on the input).

Tests (each per corner):
  loop   : closed loop (digital load driven by clk_out), strong carrier with an ISO pause, then carrier
           removed for good -> pause must be detected and clk_out must stay quiet (no self-oscillation)
  weak   : closed loop, weak carrier 20 mV pk -> clock edge count / no false pause / period jitter
  inject : open loop, 50 mV pk sine on VDD at 1/5/13/27/50/100 MHz, no carrier -> no false clock,
           pause_out stays asserted; and with 20 mV carrier -> no false pause
  ramp   : VDD ramp 0 -> VDD in 1 us / 10 us / 100 us with carrier present -> time to first valid clock
           and bias settled; plus a 1 ms ramp without carrier (start-up circuit, bias must reach DC value)
Usage: MODEL_LIB=/home/claude/rev/lib/{c}_tm.lib.spice python3 supply.py [tests] [corners]
"""
import subprocess, tempfile, os, sys, re, json, numpy as np
from multiprocessing import Pool
HERE = os.path.dirname(os.path.abspath(__file__))
AFE = os.path.abspath(os.environ.get("AFE_FILE", f"{HERE}/../nfc_afe_ana.spice"))
PDK = os.environ.get("PDK_ROOT", "/foss/pdks")
def MODELS(c):
    m = os.environ.get("MODEL_LIB")
    return f".include {m.format(c=c)}\n.param rx_scale=1 cx_scale=1" if m else f".lib {PDK}/sky130A/libs.tech/ngspice/sky130.lib.spice {c}"
CORN = {"tt27": ("tt", 27, 1.8), "ss-40": ("ss", -40, 1.62), "ss125": ("ss", 125, 1.62), "ff-40": ("ff", -40, 1.98), "ff125": ("ff", 125, 1.98)}
W = 2 * np.pi * 13.56e6

def rails(vdd, vsrc, rpdn=1.8, lpkg=2e-9, cdec=25e-12, csw=9e-12, digital=True):
    """on-chip nodes vdi/vsi; digital load driven from clk"""
    d = f"""V0 vext 0 {vsrc}
Lv vext v1 {lpkg}
Rv v1 vdi {rpdn}
Lg 0 g1 {lpkg}
Rg g1 vsi {rpdn}
Cdec vdi cd {cdec}
Rdec cd vsi 1
"""
    if digital:
        d += f"""Xd1 clk d1 vdi vsi dig_inv wn=2 wp=4
Xd2 d1 d2 vdi vsi dig_inv wn=8 wp=16
Xd3 d2 d3 vdi vsi dig_inv wn=30 wp=60
Csw d3 vsi {csw}
"""
    return d

ANAME = os.environ.get("AFE_NAME", "nfc_afe_ana")
RINT = float(os.environ.get("RINT", "0"))   # lumped macro-internal supply-route R per rail (min-width DRT routes)
def afe(tmvt=False):
    s = "vdi" if tmvt else "vsi"
    if RINT > 0:   # whole macro (incl. its own clk_out / pause_out drivers) behind RINT on each rail: pessimistic sharing
        r = f"Rida vdi vda {RINT}\nRisa vsi vsa {RINT}\n"
        return r + f"Xafe pad clk pause tmo vsi {s} vsi vsi vsi vsi vsi vsi {s} vsi vda vsa {ANAME}\nRpad pinx pad 500\nCpad pad 0 5p\n"
    return f"Xafe pad clk pause tmo vsi {s} vsi vsi vsi vsi vsi vsi {s} vsi vdi vsi {ANAME}\nRpad pinx pad 500\nCpad pad 0 5p\n"

def run(net, probes, tstop, step="0.05n", extra="", _retry=True):
    try:
        return _run(net, probes, tstop, step, extra)
    except Exception:
        if not _retry: raise
        # convergence retry (timestep too small on sharp edges): gear integration, looser reltol
        return _run(net.replace(".option temp=", ".option method=gear reltol=2e-3\n.option temp=", 1), probes, tstop, step, extra)

def _run(net, probes, tstop, step="0.05n", extra=""):
    d = tempfile.mkdtemp(dir="/tmp")
    open(f"{d}/.spiceinit", "w").write("set ngbehavior=hsa\nset ng_nomodcheck\nset skywaterpdk\nset num_threads=1\n")
    open(f"{d}/tb.sp", "w").write(net + f"""
.tran {step} {tstop}
.control
run
wrdata out.txt {' '.join(probes)}
{extra}
.endc
.end
""")
    o = subprocess.run(["ngspice", "-b", "tb.sp"], cwd=d, capture_output=True, text=True)
    try:
        a = np.loadtxt(f"{d}/out.txt")
    except Exception:
        print("SIM FAILED:", o.stderr[-500:].replace("\n", " | "), flush=True); raise
    return a[:, 0], a[:, 1::2], o.stdout

def edges(t, x, th):
    b = x > th; e = np.where(b[1:] != b[:-1])[0]
    return t[e], b[e + 1]

DIG_INV = """.subckt dig_inv in out VDD VSS wn=1 wp=2
Xn out in VSS VSS sky130_fd_pr__nfet_01v8 L=0.15 W={wn} nf=1
Xp out in VDD VDD sky130_fd_pr__pfet_01v8 L=0.15 W={wp} nf=1
.ends
"""
def hdr(c, T):
    return f"* supply\n{MODELS(c)}\n.include {AFE}\n.option temp={T}\n" + DIG_INV

def t_loop(key, csw):
    c, T, V = CORN[key]
    # carrier on 0..3 us, ISO pause 2.06 us at 3 us (Q=12 ringdown), back on 5.06..7 us, then off for good
    net = hdr(c, T) + rails(V, V, csw=csw) + afe() + f"""
.param tau={{2*12/{W}}}
Benv env 0 V = {{ (time<3u) ? 1 : (time<5.06u) ? exp(-(time-3u)/tau) : (time<7u) ? 1-(1-exp(-2.06u/tau))*exp(-(time-5.06u)/tau) : (1-(1-exp(-2.06u/tau))*exp(-(1.94u)/tau))*exp(-(time-7u)/tau) }}
Bpin pinx 0 V = {{ {V/2} + 0.6*v(env)*sin({W}*time) }}
"""
    t, a, _ = run(net, ["v(clk,vsi)", "v(pause,vsi)", "v(vdi,vsi)"], "12u")
    clk, pz, vd = a[:, 0], a[:, 1], a[:, 2]
    ce, _ = edges(t, clk, V / 2); pe, pv = edges(t, pz, V / 2)
    on1 = pe[(pe > 3e-6) & pv]; off1 = pe[(pe > 5e-6) & ~pv]; on2 = pe[(pe > 7e-6) & pv]
    late = ce[ce > 10e-6]
    m = t > 1e-6
    return dict(test="loop", corner=key, csw_pF=csw * 1e12,
                vdd_ripple_mVpp=float((vd[m & (t < 3e-6)].max() - vd[m & (t < 3e-6)].min()) * 1e3),
                vdd_min=float(vd[m & (t < 3e-6)].min()),
                false_pause_before=bool(any((pe > 1e-6) & (pe < 3e-6) & pv)),
                pause_detect_us=float(on1[0] - 3e-6) * 1e6 if len(on1) else None,
                margin_us=float(5.06e-6 - on1[0]) * 1e6 if len(on1) else None,
                release_ns=float(off1[0] - ce[ce > 5.06e-6].min()) * 1e9 if len(off1) and any(ce > 5.06e-6) else None,
                final_off_detect_us=float(on2[0] - 7e-6) * 1e6 if len(on2) else None,
                clk_edges_after_10us=int(len(late)),
                pause_high_at_end=bool(pz[-1] > V / 2))

def t_weak(key, csw, amp=0.02):
    c, T, V = CORN[key]
    out = {}
    for dig in (False, True):
        net = hdr(c, T) + rails(V, V, csw=csw, digital=dig) + afe() + f"Bpin pinx 0 V = {{ {V/2} + {amp}*sin({W}*time) }}\n"
        t, a, _ = run(net, ["v(clk,vsi)", "v(pause,vsi)"], "4u")
        ce, cv = edges(t, a[:, 0], V / 2); r = ce[(ce > 1e-6) & cv]
        per = np.diff(r)
        out["dig" if dig else "nodig"] = dict(rise_edges=int(len(r)), exp=int(round(3e-6 * 13.56e6)),
            jit_pp_ns=float((per.max() - per.min()) * 1e9) if len(per) > 2 else None,
            false_pause=bool((a[:, 1][t > 1e-6] > V / 2).any()))
    return dict(test="weak", corner=key, csw_pF=csw * 1e12, amp_mV=amp * 1e3, **{f"{k}_{kk}": vv for k, v in out.items() for kk, vv in v.items()})

def t_inject(key, f, amp_c):
    c, T, V = CORN[key]
    net = hdr(c, T) + rails(V, f"SIN({V} 0.05 {f})", digital=False) + afe() + f"Bpin pinx 0 V = {{ {V/2} + {amp_c}*sin({W}*time) }}\n"
    t, a, _ = run(net, ["v(clk,vsi)", "v(pause,vsi)"], "4u")
    ce, cv = edges(t, a[:, 0], V / 2); r = ce[(ce > 1e-6) & cv]
    pz = a[:, 1][t > 1.5e-6] > V / 2
    return dict(test="inject", corner=key, f_MHz=f / 1e6, carrier_mV=amp_c * 1e3, rise_edges=int(len(r)),
                exp=int(round(3e-6 * 13.56e6)) if amp_c else 0,
                pause_frac_high=float(pz.mean()))

def t_ramp(key, tr, carrier=True):
    c, T, V = CORN[key]
    tstop = max(3 * tr, tr + 6e-6)
    src = f"PWL(0 0 {tr} {V})"
    amp = 0.6 if carrier else 0
    net = hdr(c, T) + rails(V, src, digital=carrier) + afe() + f"Bpin pinx 0 V = {{ v(vext)/2 + {amp}*sin({W}*time) }}\n"
    step = "0.05n" if carrier else f"{tr/20000:.3g}"
    t, a, _ = run(net, ["v(clk,vsi)", "v(pause,vsi)", "v(xafe.nb,vsi)", "v(vdi,vsi)", "i(V0)"], f"{tstop:.4g}", step=step)
    clk, pz, nb, vd, iv = a[:, 0], a[:, 1], a[:, 2], a[:, 3], -a[:, 4]
    tv = t[np.argmax(vd > 0.9 * V)]
    nbf = nb[-1]
    tset = t[np.where(np.abs(nb - nbf) > 0.02 * nbf)[0][-1]] if any(np.abs(nb - nbf) > 0.02 * nbf) else 0
    r = dict(test="ramp", corner=key, ramp_us=tr * 1e6, carrier=carrier, nb_final=float(nbf),
             bias_settle_after_90pct_us=float(tset - tv) * 1e6, i_end_uA=float(iv[-200:].mean() * 1e6))
    if carrier:
        ce, cv = edges(t, clk, V / 2)
        # first time after which clock edges are continuous (no gap > 100 ns)
        rr = ce[cv]; gaps = np.where(np.diff(rr) > 100e-9)[0]
        tok = rr[gaps[-1] + 1] if len(gaps) else (rr[0] if len(rr) else np.nan)
        pe, pv = edges(t, pz, V / 2)
        r.update(clk_valid_after_90pct_us=float(tok - tv) * 1e6, pause_low_at_end=bool(pz[-1] < V / 2),
                 pause_last_fall_us=float(pe[~pv][-1] * 1e6) if any(~pv) else None)
    return r

def job(j):
    f = {"loop": t_loop, "weak": t_weak, "inject": t_inject, "ramp": t_ramp}[j[0]]
    try:
        r = f(*j[1:])
    except Exception as e:
        r = dict(test=j[0], args=str(j[1:]), error=str(e)[:200])
    print(json.dumps(r), flush=True)
    return r

if __name__ == "__main__":
    tests = [a for a in sys.argv[1:] if a in ("loop", "weak", "inject", "ramp")] or ["loop", "weak", "inject", "ramp"]
    corners = [a for a in sys.argv[1:] if a in CORN] or ["tt27", "ss-40", "ff-40"]
    jobs = []
    for k in corners:
        if "loop" in tests: jobs += [("loop", k, 9e-12), ("loop", k, 27e-12)]
        if "weak" in tests: jobs += [("weak", k, 9e-12), ("weak", k, 27e-12)]
        if "inject" in tests and k != "ff-40": jobs += [("inject", k, f, 0.02) for f in (1e6, 5e6, 13e6, 27e6, 50e6, 100e6)] + [("inject", k, f, 0) for f in (13e6, 27e6, 100e6)]
        if "ramp" in tests: jobs += [("ramp", k, tr) for tr in (1e-6, 10e-6)] + [("ramp", k, 1e-3, False)]
    with Pool(int(os.environ.get("NP", "2"))) as p:
        res = p.map(job, jobs, chunksize=1)
    out = os.environ.get("OUT", f"{HERE}/supply_results.jsonl")
    with open(out, "a") as fh:
        for r in res: fh.write(json.dumps(r) + "\n")
