v {xschem version=3.4.4 file_version=1.2}
G {}
K {}
V {}
S {}
E {}
T {nfc_res320k - 320 kOhm xhigh_po poly resistor macro (w=0.35 l=57.33)} -40 -160 0 0 0.3 0.3 {}
C {sky130_fd_pr/res_xhigh_po_0p35.sym} 200 0 0 0 {name=R L=57.33 model=res_xhigh_po_0p35 spiceprefix=X mult=1}
C {iopin.sym} 300 -80 0 0 {name=p_r1 lab=r1}
C {iopin.sym} 300 80 0 0 {name=p_r0 lab=r0}
C {iopin.sym} 120 0 0 1 {name=p_vsub lab=vsub}
N 200 -30 200 -80 {}
N 200 -80 300 -80 {}
N 200 30 200 80 {}
N 200 80 300 80 {}
N 120 0 180 0 {}
