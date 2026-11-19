import subprocess, os, sys, re, itertools, numpy as np, tempfile
LIB="/foss/pdks/sky130A/libs.tech/ngspice/sky130.lib.spice"
SC="/foss/pdks/sky130A/libs.ref/sky130_fd_sc_hd/spice/sky130_fd_sc_hd.spice"
def amp_variant(stages):
    s=open('nfc_afe.spice').read()
    if stages==1:
        s=s.replace("Xi2 a1 VSS VSS VDD VDD a2 sky130_fd_sc_hd__inv_1\n","").replace("Xs1 a2 q","Xs1 a1 q")
    return s
def run(stages, corner, temp, vdd, amp, extra=""):
    d=tempfile.mkdtemp(dir='/tmp')
    open(f'{d}/afe.spice','w').write(amp_variant(stages))
    open(f'{d}/.spiceinit','w').write(open('.spiceinit').read())
    tb=f"""* sens
.lib {LIB} {corner}
.include {SC}
.include afe.spice
.option temp={temp}
VDD vdd 0 {vdd}
Bpin pinx 0 V = {{ 0.9 + {amp}*sin(8.5199e7*time) }}
Rpad pinx pad 500
Cpad pad 0 5p
Xafe pad lmp clk pause 0 vdd 0 nfc_afe
.tran 0.5n 4u
.control
run
wrdata out.txt v(clk) v(pause)
meas tran iavg AVG i(VDD) from=2u to=4u
.endc
.end
"""
    open(f'{d}/tb.spice','w').write(tb)
    o=subprocess.run(['ngspice','-b','tb.spice'],cwd=d,capture_output=True,text=True).stdout
    dd=np.loadtxt(f'{d}/out.txt'); t=dd[:,0]; clk=dd[:,1]>vdd/2; p=dd[:,3]
    m=t>2e-6; e=np.sum(clk[m][1:]!=clk[m][:-1])
    i=float(re.search(r'iavg\s*=\s*(\S+)',o).group(1))
    return e, p[m].max(), -i
if __name__=="__main__":
    stages=int(sys.argv[1])
    for corner,temp,vdd in [("tt",27,1.8),("ss",125,1.62),("ff",-40,1.98),("sf",27,1.8),("fs",27,1.8)]:
        res=[]
        for amp in [0.005,0.01,0.02,0.04]:
            e,pm,i=run(stages,corner,temp,vdd,amp)
            res.append(f"{amp*1e3:.0f}mV:{e}edges{'/P!' if pm>0.9 else ''}")
        print(stages,corner,temp,vdd," ".join(res), f"I={i*1e6:.0f}uA", flush=True)
