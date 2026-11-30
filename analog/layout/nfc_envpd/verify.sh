#!/bin/bash
# Independent signoff of the delivered nfc_envpd views with the local tools (magic DRC, netgen LVS against the
# schematic), without re-generating the layout.  Writes verify/drc.txt and verify/nfc_envpd.lvs.out.
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"
export PDK_ROOT=${PDK_ROOT:-/foss/pdks}
RC=$PDK_ROOT/sky130A/libs.tech/magic/sky130A.magicrc
V=$HERE/verify; rm -rf $V; mkdir -p $V; cd $V
python3 $HERE/lvsref.py $HERE/../../ana/nfc_envpd.spice nfc_envpd nfc_envpd_lvs_ref.spice
cat > v.tcl <<T
gds read $HERE/nfc_envpd.gds
load nfc_envpd
select top cell
drc euclidean on
drc style drc(full)
drc check
drc catchup
puts "DRCCOUNT [drc list count total]"
set fd [open drc.txt w]
puts \$fd [drc listall why]
close \$fd
extract do local
extract all
ext2spice lvs
ext2spice -o nfc_envpd.lvs.spice
quit -noprompt
T
magic -dnull -noconsole -rcfile $RC v.tcl > magic.log 2>&1
grep DRCCOUNT magic.log
netgen -batch lvs "nfc_envpd.lvs.spice nfc_envpd" "nfc_envpd_lvs_ref.spice nfc_envpd" $PDK_ROOT/sky130A/libs.tech/netgen/sky130A_setup.tcl nfc_envpd.lvs.out > lvs.log 2>&1
grep -E "^Final result" nfc_envpd.lvs.out | tail -1
grep -q "Property errors" nfc_envpd.lvs.out && echo "Property errors were found" || true
(cd $HERE && md5sum -c envpd_md5.txt --status) && echo "views match envpd_md5.txt" || echo "views differ from envpd_md5.txt"
