v {xschem version=3.4.4 file_version=1.2}
G {}
K {}
V {}
S {}
E {}
T {nfc_cap1p - 1 pF MIM capacitor macro (21 x 21 um); c1 = top plate (met4), c0 = bottom plate (met3)} -40 -160 0 0 0.3 0.3 {}
C {sky130_fd_pr/cap_mim_m3_1.sym} 200 0 0 0 {name=C model=cap_mim_m3_1 W=21 L=21 MF=1 spiceprefix=X}
C {iopin.sym} 300 -80 0 0 {name=p_c1 lab=c1}
C {iopin.sym} 300 80 0 0 {name=p_c0 lab=c0}
N 200 -30 200 -80 {}
N 200 -80 300 -80 {}
N 200 30 200 80 {}
N 200 80 300 80 {}
