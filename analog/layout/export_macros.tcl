# SPICE/GDS/LEF export + DRC of the passive macros (run after mk_macros.tcl, in a fresh session).
# Order matters: GDS/LEF are written with the default CIF output style BEFORE switching to the
# drc(full) style (that style does not emit the URPM implant layer 79/20).
foreach c {nfc_res320k nfc_cap1p} {
    load $c
    extract all
    ext2spice lvs
    ext2spice -o $c.spice
}
foreach c {nfc_res320k nfc_cap1p} {
    load $c
    select top cell
    gds write $c.gds
    if {$c eq "nfc_cap1p"} { lef write $c.lef -hide } else { lef write $c.lef }
}
drc style drc(full)
foreach c {nfc_res320k nfc_cap1p} {
    load $c
    select top cell
    drc check
    drc catchup
    puts "DRC(full) $c : [drc listall count total]"
}
quit -noprompt
