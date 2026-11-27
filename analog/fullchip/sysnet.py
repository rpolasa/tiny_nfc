"""System netlist: reader (driver + series-tuned coil) -- K -- tag board (coil, tank, TVS, external LM,
capacitive tap, tap bias, BAT54S clamp) -- TT analog pin path -- both AFEs on ua[0]:
nfc_afe_ana (post-layout, magic C extraction; selected) and nfc_afe (std-cell AFE, transistor level, loading only)."""
import numpy as np
REV = "/home/claude/rev"
import os
PEX = os.environ.get("AFE_ANA", "/home/claude/gh_tiny_nfc/analog/ana/nfc_afe_ana.spice")
SCH = PEX.endswith("nfc_afe_ana.spice")   # schematic netlist: schematic port order
FC = 13.56e6; W = 2*np.pi*FC

P = dict(
    # reader: driver Rs + series C + coil; tau_r = 2*Lr/Rr
    Lr=1.5e-6, tau_r=0.25e-6, K=0.05,
    # tag board
    Lt=1.2973e-6, Q=10.0, Ctap1=10e-12, Ctap2=100e-12, Rbias=100e3, Vtvs=6.0,
    Rlm=150.0, Ron=3.0, lm_dly=15e-9, lm_tr=10e-9,
    # TT analog pin path (as in the corner review)
    Rpad=500.0, Cpad=5e-12,
    H=1.5,                      # target field at the tag, A/m (ISO 14443-2 Hmin)
    NA=7.22e-3,                 # tag coil N*A (m^2): 40x40 mm, ~4.5 turns -> 0.773 V/(A/m) EMF
    vdd=1.8, v33=3.3, temp=27, mos="tt", rc="tt",
)

def derived(p):
    d = dict(p)
    d["Rr"] = 2*p["Lr"]/p["tau_r"]
    d["Cr"] = 1/(W**2*p["Lr"])
    d["Rp"] = p["Q"]*W*p["Lt"]
    # tag-side capacitance: tap series (Ctap1 in series with Ctap2 + Cpad + ~2x BAT54 Cj(0.9V))
    cj = 2*10e-12/np.sqrt(1+0.9/0.35)**1   # BAT54 CJO 10 pF, M=1/2... rough: Cj(V) = CJO/sqrt(1+V/VJ)
    cbot = p["Ctap2"] + p["Cpad"] + cj
    d["Cser"] = p["Ctap1"]*cbot/(p["Ctap1"]+cbot)
    d["Ct"] = 1/(W**2*p["Lt"]) - d["Cser"]
    # open-circuit EMF needed for field H: V = w*mu0*N*A*H ; reader current Ir = V/(w*M)
    M = p["K"]*np.sqrt(p["Lr"]*p["Lt"])
    Voc = W*4e-7*np.pi*p["NA"]*p["H"]
    d["M"] = M; d["Voc"] = Voc
    d["Ir"] = Voc/(W*M)
    # reflected tag impedance (series-equivalent of coil loop at resonance) to size the drive
    Zt = (W*p["Lt"])**2/d["Rp"]
    Zrefl = (W*M)**2/Zt
    d["Vd"] = d["Ir"]*(d["Rr"]+Zrefl)
    return d

def netlist(d, env_pwl, lm_pwl, tstop, tstart_save=0.0, step=0.1e-9, maxstep=0.5e-9, save=None, uic_off=False):
    save = save or ("v(env) v(tank) v(tap) v(pin) v(clk) v(pause) v(lmg) i(vsense)" +
                    (" v(xana.inp) v(xana.a2p) v(xana.a2n) v(xana.co) v(xana.ck) v(xana.x) v(xana.vt) v(xana.nb)" if SCH else ""))
    XANA = ("Xana pin clk pause tmo sct 0 0 0 0 0 0 0 0 0 vdd 0 nfc_afe_ana" if SCH else
            "Xana vdd 0 clk pause pin 0 0 sct tmo 0 0 0 0 0 0 0 nfc_afe_ana")
    return f"""* tiny_nfc full-chip system
.include {REV}/lib/{d['mos']}_tm.lib.spice
.include {REV}/sc_hd_used.spice
.include {PEX}
.option temp={d['temp']}
.param rx_scale=1 cx_scale=1
VDD vdd 0 {d['vdd']}
V33 v33 0 {d['v33']}
* ---------------- reader: 100% ASK driver (output held at 0 V during the pause), series-tuned coil
Venv env 0 PWL({env_pwl})
Bdrv drv 0 V = {{ {d['Vd']:.6g}*v(env)*sin({W:.9g}*time) }}
Rdrv drv r1 {d['Rr']:.6g}
Cr r1 r2 {d['Cr']:.6g}
Vsense r2 r3 0
Lr r3 0 {d['Lr']:.6g}
Ktr Lr Lt {d['K']}
* ---------------- tag board
Lt tank 0 {d['Lt']:.6g}
Ct tank 0 {d['Ct']:.6g}
Rq tank 0 {d['Rp']:.6g}
Btvs tank 0 I = {{ v(tank)>{d['Vtvs']} ? (v(tank)-{d['Vtvs']}) : (v(tank)<-{d['Vtvs']} ? (v(tank)+{d['Vtvs']}) : 0) }}
* external load modulation: uo[0] -> TT output path ({d['lm_dly']*1e9:.0f} ns) -> MOSFET (Ron {d['Ron']}) + {d['Rlm']} ohm across the tank
Vlmg lmg0 0 PWL({lm_pwl})
Elmg lmg 0 lmg0 0 1
Glm tank 0 cur = {{ v(tank)/({d['Rlm']}+{d['Ron']}) * v(lmg) }}
* capacitive tap + bias + BAT54S clamp
C3 tank tap {d['Ctap1']}
C4 tap 0 {d['Ctap2']}
Rb1 tap vdd {d['Rbias']}
Rb2 tap 0 {d['Rbias']}
Dlo 0 tap dbat54
Dhi tap vdd dbat54
.model dbat54 D(IS=2e-7 N=1.04 RS=2 CJO=10p VJ=0.35 M=0.5 BV=30)
* TT analog pin path
Rpad tap pin {d['Rpad']}
Cpad pin 0 {d['Cpad']}
* ---------------- chip: both AFEs on ua[0]; uio[1]=0 -> the transistor-level AFE clocks the core
{XANA}
Rtmo tmo 0 1e9
* std-cell AFE (fallback) input load on ua[0]: 0.9 pF MIM into a ~20 fF gate node + ~10 fF bottom-plate parasitic
Csc1 pin scg 0.9p
Csc2 scg 0 20f
Rscg scg 0 640k
Csc3 pin 0 10f
.tran {step} {tstop} {tstart_save} {maxstep}
.save {save}
.control
set filetype=binary
run
write out.raw {save}
.endc
.end
"""
