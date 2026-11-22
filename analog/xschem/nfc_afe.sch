v {xschem version=3.4.4 file_version=1.2}
G {}
K {}
V {}
S {}
E {}
T {nfc_afe - NFC analog front end (same netlist as analog/spice/nfc_afe.spice)} 0 -330 0 0 0.5 0.5 {}
T {clock recovery: self-biased inverter amplifier + Schmitt  ->  clk_out} 0 -270 0 0 0.3 0.3 {}
T {missing-pulse detector: edge pulse (8 x dlybuf + XOR) resets RC timer; no carrier -> pause_out} 560 260 0 0 0.3 0.3 {}
T {load modulation: 4 x einvp_8 open-drain pull-down of lm_pad} 1500 760 0 0 0.3 0.3 {}
C {iopin.sym} 0 -220 0 0 {name=p_VDD lab=VDD}
C {iopin.sym} 0 -190 0 0 {name=p_VSS lab=VSS}
C {ipin.sym} 0 0 0 0 {name=p_rf_in lab=rf_in}
C {nfc_cap1p.sym} 110 0 0 0 {name=XCin }
C {sky130_stdcells/inv_1.sym} 260 0 0 0 {name=Xi1 VGND=VSS VNB=VSS VPB=VDD VPWR=VDD prefix=sky130_fd_sc_hd__}
C {nfc_res320k.sym} 220 -90 0 1 {name=XRf2 }
C {nfc_res320k.sym} 340 -90 0 1 {name=XRf1 }
C {nfc_schmitt.sym} 460 0 0 0 {name=Xs1 }
C {sky130_stdcells/clkbuf_2.sym} 640 0 0 0 {name=Xb1 VGND=VSS VNB=VSS VPB=VDD VPWR=VDD prefix=sky130_fd_sc_hd__}
C {opin.sym} 760 0 0 0 {name=p_clk_out lab=clk_out}
C {lab_wire.sym} 180 0 0 0 {name=n_g1 sig_type=std_logic lab=g1}
C {lab_wire.sym} 380 0 0 0 {name=n_a1 sig_type=std_logic lab=a1}
C {lab_wire.sym} 540 0 0 0 {name=n_q sig_type=std_logic lab=q}
C {lab_wire.sym} 280 -90 0 0 {name=n_rfm sig_type=std_logic lab=rfm}
C {lab_pin.sym} 220 -140 0 1 {name=l18 sig_type=std_logic lab=VSS}
C {lab_pin.sym} 340 -140 0 1 {name=l19 sig_type=std_logic lab=VSS}
C {lab_pin.sym} 460 -50 0 1 {name=l20 sig_type=std_logic lab=VDD}
C {lab_pin.sym} 460 50 0 1 {name=l21 sig_type=std_logic lab=VSS}
C {sky130_stdcells/clkdlybuf4s50_1.sym} 620 180 0 0 {name=Xd1 VGND=VSS VNB=VSS VPB=VDD VPWR=VDD prefix=sky130_fd_sc_hd__}
C {lab_wire.sym} 690.0 180 0 0 {name=n_d1 sig_type=std_logic lab=d1}
C {sky130_stdcells/clkdlybuf4s50_1.sym} 760 180 0 0 {name=Xd2 VGND=VSS VNB=VSS VPB=VDD VPWR=VDD prefix=sky130_fd_sc_hd__}
C {lab_wire.sym} 830.0 180 0 0 {name=n_d2 sig_type=std_logic lab=d2}
C {sky130_stdcells/clkdlybuf4s50_1.sym} 900 180 0 0 {name=Xd3 VGND=VSS VNB=VSS VPB=VDD VPWR=VDD prefix=sky130_fd_sc_hd__}
C {lab_wire.sym} 970.0 180 0 0 {name=n_d3 sig_type=std_logic lab=d3}
C {sky130_stdcells/clkdlybuf4s50_1.sym} 1040 180 0 0 {name=Xd4 VGND=VSS VNB=VSS VPB=VDD VPWR=VDD prefix=sky130_fd_sc_hd__}
C {lab_wire.sym} 1110.0 180 0 0 {name=n_d4 sig_type=std_logic lab=d4}
C {sky130_stdcells/clkdlybuf4s50_1.sym} 1180 180 0 0 {name=Xd5 VGND=VSS VNB=VSS VPB=VDD VPWR=VDD prefix=sky130_fd_sc_hd__}
C {lab_wire.sym} 1250.0 180 0 0 {name=n_d5 sig_type=std_logic lab=d5}
C {sky130_stdcells/clkdlybuf4s50_1.sym} 1320 180 0 0 {name=Xd6 VGND=VSS VNB=VSS VPB=VDD VPWR=VDD prefix=sky130_fd_sc_hd__}
C {lab_wire.sym} 1390.0 180 0 0 {name=n_d6 sig_type=std_logic lab=d6}
C {sky130_stdcells/clkdlybuf4s50_1.sym} 1460 180 0 0 {name=Xd7 VGND=VSS VNB=VSS VPB=VDD VPWR=VDD prefix=sky130_fd_sc_hd__}
C {lab_wire.sym} 1530.0 180 0 0 {name=n_d7 sig_type=std_logic lab=d7}
C {sky130_stdcells/clkdlybuf4s50_1.sym} 1600 180 0 0 {name=Xd8 VGND=VSS VNB=VSS VPB=VDD VPWR=VDD prefix=sky130_fd_sc_hd__}
C {sky130_stdcells/xor2_1.sym} 1760 160 0 0 {name=Xx1 VGND=VSS VNB=VSS VPB=VDD VPWR=VDD prefix=sky130_fd_sc_hd__}
C {lab_wire.sym} 1670.0 180 0 0 {name=n_d8 sig_type=std_logic lab=d8}
C {sky130_stdcells/einvp_8.sym} 1920 120 0 0 {name=Xdis VGND=VSS VNB=VSS VPB=VDD VPWR=VDD prefix=sky130_fd_sc_hd__}
C {lab_wire.sym} 1850 160 0 0 {name=n_pls sig_type=std_logic lab=pls}
C {nfc_res320k.sym} 2000 40 0 0 {name=XRt }
C {nfc_cap1p.sym} 2040 190 1 0 {name=XCt }
C {nfc_schmitt.sym} 2140 120 0 0 {name=Xs2 }
C {sky130_stdcells/buf_2.sym} 2260 120 0 0 {name=Xb2 VGND=VSS VNB=VSS VPB=VDD VPWR=VDD prefix=sky130_fd_sc_hd__}
C {opin.sym} 2380 120 0 0 {name=p_pause_out lab=pause_out}
C {lab_pin.sym} 2040 240 0 1 {name=l46 sig_type=std_logic lab=VSS}
C {lab_pin.sym} 2000 -10 0 1 {name=l47 sig_type=std_logic lab=VSS}
C {lab_wire.sym} 2200 120 0 0 {name=n_p sig_type=std_logic lab=p}
C {lab_wire.sym} 2040 120 0 0 {name=n_vt sig_type=std_logic lab=vt}
C {lab_pin.sym} 2140 70 0 1 {name=l50 sig_type=std_logic lab=VDD}
C {lab_pin.sym} 2140 170 0 1 {name=l51 sig_type=std_logic lab=VSS}
C {sky130_stdcells/conb_1.sym} 1700 300 0 0 {name=Xtie VGND=VSS VNB=VSS VPB=VDD VPWR=VDD prefix=sky130_fd_sc_hd__}
C {lab_wire.sym} 1860 40 0 0 {name=n_hi sig_type=std_logic lab=hi}
C {lab_pin.sym} 1760.0 350.0 0 0 {name=l54 sig_type=std_logic lab=lo}
C {sky130_stdcells/einvp_8.sym} 1920 320 0 0 {name=Xlm0 VGND=VSS VNB=VSS VPB=VDD VPWR=VDD prefix=sky130_fd_sc_hd__}
C {sky130_stdcells/einvp_8.sym} 1920 420 0 0 {name=Xlm1 VGND=VSS VNB=VSS VPB=VDD VPWR=VDD prefix=sky130_fd_sc_hd__}
C {sky130_stdcells/einvp_8.sym} 1920 520 0 0 {name=Xlm2 VGND=VSS VNB=VSS VPB=VDD VPWR=VDD prefix=sky130_fd_sc_hd__}
C {sky130_stdcells/einvp_8.sym} 1920 620 0 0 {name=Xlm3 VGND=VSS VNB=VSS VPB=VDD VPWR=VDD prefix=sky130_fd_sc_hd__}
C {ipin.sym} 1760 700 0 0 {name=p_lm_in lab=lm_in}
C {opin.sym} 2080 700 0 0 {name=p_lm_pad lab=lm_pad}
N 0 0 80 0 {}
N 140 0 180 0 {}
N 180 0 220 0 {}
N 180 0 180 -90 {}
N 260 -90 280 -90 {}
N 280 -90 300 -90 {}
N 300 0 380 0 {}
N 380 0 420 0 {}
N 380 0 380 -90 {}
N 500 0 540 0 {}
N 540 0 600 0 {}
N 680 0 760 0 {}
N 220 -120 220 -140 {}
N 340 -120 340 -140 {}
N 460 -30 460 -50 {}
N 460 30 460 50 {}
N 540 0 540 100 {}
N 540 100 540 180 {}
N 540 180 580 180 {}
N 660 180 690.0 180 {}
N 690.0 180 720 180 {}
N 800 180 830.0 180 {}
N 830.0 180 860 180 {}
N 940 180 970.0 180 {}
N 970.0 180 1000 180 {}
N 1080 180 1110.0 180 {}
N 1110.0 180 1140 180 {}
N 1220 180 1250.0 180 {}
N 1250.0 180 1280 180 {}
N 1360 180 1390.0 180 {}
N 1390.0 180 1420 180 {}
N 1500 180 1530.0 180 {}
N 1530.0 180 1560 180 {}
N 1640 180 1670.0 180 {}
N 1670.0 180 1700 180 {}
N 540 100 1680 100 {}
N 1680 100 1680 140 {}
N 1680 140 1700 140 {}
N 1820 160 1850 160 {}
N 1850 160 1880 160 {}
N 1960 120 2040 120 {}
N 2040 120 2100 120 {}
N 2040 40 2040 120 {}
N 2040 120 2040 160 {}
N 2040 220 2040 240 {}
N 2000 10 2000 -10 {}
N 2180 120 2200 120 {}
N 2200 120 2220 120 {}
N 2300 120 2380 120 {}
N 2140 90 2140 70 {}
N 2140 150 2140 170 {}
N 1960 40 1860 40 {}
N 1860 40 1860 120 {}
N 1860 120 1860 280 {}
N 1860 280 1860 320 {}
N 1860 320 1860 420 {}
N 1860 420 1860 520 {}
N 1860 520 1860 620 {}
N 1860 120 1880 120 {}
N 1760 280 1860 280 {}
N 1760 320 1760 350 {}
N 1860 320 1880 320 {}
N 1840 360 1880 360 {}
N 1960 320 2000 320 {}
N 1860 420 1880 420 {}
N 1840 460 1880 460 {}
N 1960 420 2000 420 {}
N 1860 520 1880 520 {}
N 1840 560 1880 560 {}
N 1960 520 2000 520 {}
N 1860 620 1880 620 {}
N 1840 660 1880 660 {}
N 1960 620 2000 620 {}
N 1840 360 1840 460 {}
N 1840 460 1840 560 {}
N 1840 560 1840 660 {}
N 1840 660 1840 700 {}
N 1840 700 1760 700 {}
N 2000 320 2000 420 {}
N 2000 420 2000 520 {}
N 2000 520 2000 620 {}
N 2000 620 2000 700 {}
N 2000 700 2080 700 {}
