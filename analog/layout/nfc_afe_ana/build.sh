#!/bin/bash
# nfc_afe_ana hard macro: device cells (magic gencell) -> placement -> OpenROAD routing (met1-met3)
#   -> magic GDS + DRC + extraction -> netgen LVS -> abstract LEF + prBoundary
# Needs magic, openroad, netgen, python3 (+gdstk).  PDK_ROOT defaults to /foss/pdks (iic-osic-tools).
#   ./build.sh            full build into ./work, results copied next to this script
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"
export PDK_ROOT=${PDK_ROOT:-/foss/pdks}
SCH=${SCH:-$HERE/../../ana/nfc_afe_ana.spice}
RC=$PDK_ROOT/sky130A/libs.tech/magic/sky130A.magicrc
TLEF=$PDK_ROOT/sky130A/libs.ref/sky130_fd_sc_hd/techlef/sky130_fd_sc_hd__nom.tlef
W=$HERE/work; rm -rf $W; mkdir -p $W/out
cp $HERE/*.py $W/; cd $W
python3 devgen.py $SCH nfc_afe_ana > out/devgen.log
python3 devgen.py $SCH nfc_afe_ana p3 >> out/devgen.log
python3 leffix.py cells
python3 lvsref.py $SCH nfc_afe_ana out/nfc_afe_ana_lvs_ref.spice
python3 place.py | tee out/place.log
openroad -no_init -exit route.tcl > out/route.log 2>&1
grep -E "Number of violations" out/route.log | tail -1
cat > mag.tcl <<T
lef read $TLEF
addpath $W/cells
def read $W/nfc_afe_ana.def -noblockage
load nfc_afe_ana
select top cell
expand
cd $W/out
save nfc_afe_ana
gds write nfc_afe_ana
drc euclidean on
drc style drc(full)
drc check
drc catchup
puts "DRCCOUNT [drc list count total]"
set fd [open drc.txt w]
puts \$fd [drc listall why]
close \$fd
lef write nfc_afe_ana_hide -hide
quit -noprompt
T
magic -dnull -noconsole -rcfile $RC mag.tcl > out/mag.log 2>&1
grep DRCCOUNT out/mag.log
cp out/mag.log out/mag.log.keep 2>/dev/null || true
cd out
# extraction in a fresh session from the saved layout (extracting in the def-read session drops the resistors)
cat > ext.tcl <<T
addpath $W/cells
load nfc_afe_ana
select top cell
extract do local
extract all
ext2spice lvs
ext2spice -o nfc_afe_ana.lvs.spice
quit -noprompt
T
magic -dnull -noconsole -rcfile $RC ext.tcl > ext.log 2>&1
echo "lvs \"nfc_afe_ana.lvs.spice nfc_afe_ana\" \"nfc_afe_ana_lvs_ref.spice nfc_afe_ana\" $PDK_ROOT/sky130A/libs.tech/netgen/sky130A_setup.tcl nfc_afe_ana.lvs.out" > lvs.tcl
netgen -batch source lvs.tcl > lvs.log 2>&1
grep -E "^Final result" nfc_afe_ana.lvs.out | tail -1
python3 ../mklef.py nfc_afe_ana_hide.lef nfc_afe_ana.lef
${PY_GDS:-python3} ../add_prb.py nfc_afe_ana.gds nfc_afe_ana.lef     # needs gdstk
cp nfc_afe_ana.gds nfc_afe_ana.lef nfc_afe_ana.lvs.out nfc_afe_ana_lvs_ref.spice $HERE/
cp nfc_afe_ana.lvs.spice $HERE/nfc_afe_ana.ext.spice
{ grep DRCCOUNT mag.log; cat drc.txt; } > $HERE/nfc_afe_ana.drc.txt
# post-layout netlist with parasitic capacitance (for ../../ana corner runs: AFE_FILE=nfc_afe_ana_pexw.spice AFE_NAME=nfc_afe_ana_pexw)
cat > pex.tcl <<T
addpath $W/cells
load nfc_afe_ana
select top cell
extract do capacitance
extract do coupling
extract all
ext2spice hierarchy on
ext2spice scale off
ext2spice cthresh 0.05
ext2spice -f ngspice -o nfc_afe_ana_pex.spice
quit -noprompt
T
magic -dnull -noconsole -rcfile $RC pex.tcl > pex.log 2>&1
cp nfc_afe_ana_pex.spice $HERE/
