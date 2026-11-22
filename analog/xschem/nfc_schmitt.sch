v {xschem version=3.4.4 file_version=1.2}
G {}
K {}
V {}
S {}
E {}
T {nfc_schmitt - std-cell Schmitt trigger: NAND4 (high threshold) / OR4 (low threshold) set-reset an SR latch} -40 -300 0 0 0.35 0.35 {}
C {iopin.sym} 0 -240 0 0 {name=p_VDD lab=VDD}
C {iopin.sym} 0 -210 0 0 {name=p_VSS lab=VSS}
C {ipin.sym} 0 0 0 0 {name=p_in lab=in}
C {sky130_stdcells/nand4_1.sym} 180 -100 0 0 {name=Xn4 VGND=VSS VNB=VSS VPB=VDD VPWR=VDD prefix=sky130_fd_sc_hd__}
C {sky130_stdcells/or4_1.sym} 180 120 0 0 {name=Xo4 VGND=VSS VNB=VSS VPB=VDD VPWR=VDD prefix=sky130_fd_sc_hd__}
C {sky130_stdcells/nand2_1.sym} 420 -80 0 0 {name=Xl1 VGND=VSS VNB=VSS VPB=VDD VPWR=VDD prefix=sky130_fd_sc_hd__}
C {sky130_stdcells/nand2_1.sym} 420 100 0 0 {name=Xl2 VGND=VSS VNB=VSS VPB=VDD VPWR=VDD prefix=sky130_fd_sc_hd__}
C {lab_wire.sym} 300 -100 0 0 {name=n_sn sig_type=std_logic lab=sn}
C {lab_wire.sym} 280 80 0 0 {name=n_rn sig_type=std_logic lab=rn}
C {opin.sym} 620 -80 0 0 {name=p_out lab=out}
C {lab_wire.sym} 560 100 0 0 {name=n_qb sig_type=std_logic lab=qb}
N 0 0 60 0 {}
N 60 -160 60 -120 {}
N 60 -120 60 -80 {}
N 60 -80 60 -40 {}
N 60 -40 60 0 {}
N 60 0 60 60 {}
N 60 60 60 100 {}
N 60 100 60 140 {}
N 60 140 60 180 {}
N 60 -160 120 -160 {}
N 60 -120 120 -120 {}
N 60 -80 120 -80 {}
N 60 -40 120 -40 {}
N 60 60 120 60 {}
N 60 100 120 100 {}
N 60 140 120 140 {}
N 60 180 120 180 {}
N 240 -100 300 -100 {}
N 300 -100 360 -100 {}
N 240 120 280 120 {}
N 280 120 280 80 {}
N 280 80 360 80 {}
N 480 -80 540 -80 {}
N 540 -80 620 -80 {}
N 540 -80 540 40 {}
N 540 40 320 40 {}
N 320 40 320 120 {}
N 320 120 360 120 {}
N 480 100 560 100 {}
N 560 100 560 -20 {}
N 560 -20 340 -20 {}
N 340 -20 340 -60 {}
N 340 -60 360 -60 {}
