# Generate the two custom passive macros used by the AFE (sky130A, magic 8.3.623)
#   nfc_res320k : xhigh poly resistor 0.35 um, 2 x 28 um snake (~328 kohm), p+ guard ring (body pin vsub)
#                 pins on met2: r0 bottom, r1 top, vsub left
#   nfc_cap1p   : MIM cap_mim_m3_1 21 x 21 um ~ 0.9 pF; pins on met4; 2.7 um keep-out ring added by
#                 add_prb.py so routed met3 respects capm.11 (MiM to unrelated met3 >= 2.68 um)
proc pin {name layer x0 y0 x1 y1 idx} {
    box ${x0}um ${y0}um ${x1}um ${y1}um
    paint $layer
    label $name FreeSans 0.1um 0 0 0 c $layer
    select area label
    port make $idx
    port class inout
    port use signal
    select clear
}
proc via1stack {x0 y0 x1 y1} {
    # met1 extends 0.08 um beyond the via1 contact area (via.5a)
    box [expr {$x0-0.08}]um [expr {$y0-0.08}]um [expr {$x1+0.08}]um [expr {$y1+0.08}]um
    paint metal1
    box ${x0}um ${y0}um ${x1}um ${y1}um
    paint via1
}
# ---------------- resistor
# 2-segment snake (2 x 28 um): the merged URPM is 1.58 um wide (urpm.1a / rpm.1 need >= 1.27 um;
# a single 0.35 um strip only gets 0.75 um). r0 pin at the bottom, r1 brought up on met2 to the top.
load nfc_res320k -force
box 0 0 0 0
magic::gencell sky130::sky130_fd_pr__res_xhigh_po_0p35 xdev w 0.35 l 28 nx 2 snake 1 guard 1 doports 0 full_metal 1
# r0: bottom-left terminal (met1 x 0.61-0.86, y 0.60-2.70)
via1stack 0.50 1.20 0.97 1.67
pin r0 metal2 0.40 1.00 1.07 1.87 1
# r1: bottom-right terminal (met1 x 1.45-1.70) -> met2 strip up to a pin at the top
via1stack 1.34 1.20 1.81 1.67
box 1.30um 1.00um 1.85um 31.00um
paint metal2
pin r1 metal2 1.20 30.40 1.95 31.20 2
# vsub: left side of the guard ring (li x -0.08-0.08) -> li pad -> mcon -> met1 -> via1 -> met2
box -0.90um 15.00um 0.08um 16.40um
paint li
box -0.75um 15.20um -0.25um 16.20um
paint mcon
box -0.83um 15.12um -0.17um 17.33um
paint metal1
box -0.75um 16.75um -0.25um 17.25um
paint via1
pin vsub metal2 -0.85 16.60 -0.15 17.30 3
writeall force
# ---------------- capacitor
load nfc_cap1p -force
box 0 0 0 0
magic::gencell sky130::sky130_fd_pr__cap_mim_m3_1 xdev w 21 l 21 nx 1 ny 1 doports 0
pin c1 metal4  8.00 8.00 13.00 13.00 1
pin c0 metal4 22.66 8.00 23.14 13.00 2
# (the 2.7 um keep-out ring is added by add_prb.py from the measured geometry; no FIXED_BBOX,
#  whose internal units differ between magic versions)
writeall force
quit -noprompt
