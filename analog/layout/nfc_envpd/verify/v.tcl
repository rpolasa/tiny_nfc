gds read /foss/designs/improvements/tiny_nfc_v7/analog/layout/nfc_envpd/nfc_envpd.gds
load nfc_envpd
select top cell
drc euclidean on
drc style drc(full)
drc check
drc catchup
puts "DRCCOUNT [drc list count total]"
set fd [open drc.txt w]
puts $fd [drc listall why]
close $fd
extract do local
extract all
ext2spice lvs
ext2spice -o nfc_envpd.lvs.spice
quit -noprompt
