"""Analog test-mux buffer characterisation (nfc_afe_ana, input 7 = tm_ext driven from a source):
DC transfer error, 0.3->1.1 V step settling into 500 ohm + 15 pF, supply current on/off, per PVT corner.
Usage: python3 tm_buffer.py [tt27 ss125 ...]   (MODEL_LIB / AFE_FILE / PDK_ROOT env as in corners_tm.py)"""
import subprocess,sys,re,numpy as np
import os
HERE = os.path.dirname(os.path.abspath(__file__))
AFE = os.environ.get("AFE_FILE", f"{HERE}/nfc_afe_ana.spice")
PDK = os.environ.get("PDK_ROOT", "/foss/pdks")
def MODELS(c):
    m = os.environ.get("MODEL_LIB")
    return f".include {m.format(c=c)}\n.param rx_scale=1 cx_scale=1" if m else f".lib {PDK}/sky130A/libs.tech/ngspice/sky130.lib.spice {c}"
def tb(c,T,V,mode,body):
    buf,byp=(V,0) if mode=="buf" else (0,V)
    return f"""* tm
{MODELS(c)}
.include {AFE}
.option temp={T}
VDD vdd 0 {V}
Vrf rf 0 {V/2}
Vs7 s7 0 {V}
Vb tb 0 {buf}
Vy ty 0 {byp}
Xa rf clk pz tmo ext 0 0 0 0 0 0 s7 tb ty vdd 0 nfc_afe_ana
Rpad tmo pad 500
Cpad pad 0 5p
Cprb pad 0 10p
Rprb pad 0 10meg
{body}
.end
"""
def run(net):
    open("t.sp","w").write(net); open(".spiceinit","w").write("set ngbehavior=hsa\nset ng_nomodcheck\nset skywaterpdk\nset num_threads=1\n")
    return subprocess.run(["ngspice","-b","t.sp"],capture_output=True,text=True).stdout
CORN=[("tt",27,1.8),("ss",125,1.62),("ss",-40,1.62),("ff",-40,1.98),("ff",125,1.98),("sf",27,1.8),("fs",27,1.8)]
for c,T,V in [x for x in CORN if (x[0]+str(x[1])) in sys.argv[1:]] or CORN:
    o=run(tb(c,T,V,"buf",f"""Vx ext 0 0.5
.control
dc Vx 0 {V} 0.01
wrdata dc.txt v(pad) i(VDD)
.endc"""))
    a=np.loadtxt("dc.txt"); vin=a[:,0]; err=a[:,1]-vin
    ok=np.abs(err)<0.02
    rng=(vin[ok].min(),vin[ok].max()) if ok.any() else (np.nan,np.nan)
    # transient step
    o=run(tb(c,T,V,"buf",f"""Vx ext 0 PULSE(0.3 1.1 1u 1n 1n 4u 8u)
.control
tran 2n 9u
wrdata tr.txt v(pad) i(VDD)
meas tran ion AVG i(VDD) from=0.5u to=0.9u
.endc"""))
    b=np.loadtxt("tr.txt"); t=b[:,0]; y=b[:,1]
    def settle(t0,tgt):
        m=(t>t0)&(t<t0+3.9e-6); tt=t[m]; yy=y[m]; tgt=yy[-1]; bad=np.where(np.abs(yy-tgt)>0.01)[0]
        return (tt[bad[-1]]-t0)*1e6 if len(bad) else 0
    ov=(y[(t>1e-6)&(t<5e-6)].max()-1.1)*1e3
    ion=-float(re.search(r"ion\s*=\s*(\S+)",o).group(1))*1e6
    # off current (no select)
    o=run(tb(c,T,V,"off","""Vx ext 0 0.5
.control
op
print i(VDD)
.endc""").replace("Vb tb 0 0","Vb tb 0 0").replace(f"Vs7 s7 0 {V}","Vs7 s7 0 0"))
    ioff=-float(re.search(r"i\(vdd\)\s*=\s*(\S+)",o).group(1))*1e6
    print(f"{c}{T} {V}V  range(|err|<20mV) {rng[0]:.2f}-{rng[1]:.2f} V  maxerr(0.1..{V-0.15:.2f}) {np.abs(err[(vin>0.1)&(vin<V-0.15)]).max()*1e3:.0f} mV  rise-settle {settle(1e-6,1.1):.2f} us  fall-settle {settle(5e-6,0.3):.2f} us  ovs {ov:.0f} mV (final {y[(t>4.8e-6)&(t<5e-6)].mean():.3f})  I_on {ion:.1f} uA  I_off {ioff:.1f} uA",flush=True)
