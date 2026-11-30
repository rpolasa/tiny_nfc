#!/bin/bash
# nfc_envpd hard macro: device cells (magic gencell) -> placement -> OpenROAD routing (met1-met3)
#   -> magic GDS + DRC + extraction -> netgen LVS -> abstract LEF + prBoundary
# Needs magic, openroad, netgen, python3 (+gdstk).  PDK_ROOT defaults to /foss/pdks (iic-osic-tools).
#   ./build.sh            full build into ./work, results copied next to this script
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"
export PDK_ROOT=${PDK_ROOT:-/foss/pdks}
SCH=${SCH:-$HERE/../../ana/nfc_envpd.spice}
RC=$PDK_ROOT/sky130A/libs.tech/magic/sky130A.magicrc
TLEF=$PDK_ROOT/sky130A/libs.ref/sky130_fd_sc_hd/techlef/sky130_fd_sc_hd__nom.tlef
W=$HERE/work
if [ "${POST_ROUTE_ONLY:-0}" = "1" ]; then
  cd $W          # reuse work/ (cells, DEF) from a previous run: only the magic / netgen steps below
else
rm -rf $W; mkdir -p $W/out
cp $HERE/*.py $W/; cd $W
python3 devgen.py $SCH nfc_envpd > out/devgen.log
python3 devgen.py $SCH nfc_envpd p3 >> out/devgen.log
python3 leffix.py cells
python3 lvsref.py $SCH nfc_envpd out/nfc_envpd_lvs_ref.spice
python3 place.py | tee out/place.log
openroad -no_init -exit route.tcl > out/route.log 2>&1
grep -E "Number of violations" out/route.log | tail -1
fi
MW=$(python3 -c "import json;print(json.load(open('place.json'))['W'])")
MH=$(python3 -c "import json;print(json.load(open('place.json'))['H'])")
# routing used per-domain strap pins (VDD_A/VDD_D/VSS_A/VSS_D); paint the full straps and make them the
# single VDD / VSS ports
STRAPFIX=$(python3 - <<P
import json; j = json.load(open("place.json")); W, H = j["W"], j["H"]
o = []
for n, segs in j["strap_pins"].items():
    y0, y1 = (0, 3.0) if n.startswith("VSS") else (H - 3.0, H)
    for a, b in segs: o.append(f"box {a}um {y0}um {b}um {y1}um\nerase labels")
for n, (y0, y1), u in (("VSS", (0, 3.0), "ground"), ("VDD", (H - 3.0, H), "power")):
    o.append(f"box 0um {y0}um {W}um {y1}um\npaint metal3\nlabel {n} c metal3\nport make\nport {n} use {u}\nport {n} class inout")
# signal pins: label + port explicitly at the DEF pin rectangles (magic versions differ in whether def read
# creates labels for PINS; explicit labels make the extracted netlist carry the ports in every version)
lay = {"met1": "metal1", "met2": "metal2", "met3": "metal3"}
for n, (l, x0, y0, x1, y1) in sorted(j["sig_pins"].items()):
    o.append(f"box {x0}um {y0}um {x1}um {y1}um\nlabel {n} c {lay[l]}\nport make\nport {n} use signal\nport {n} class inout")
print("\n".join(o))
P
)
cat > mag.tcl <<T
lef read $TLEF
addpath $W/cells
def read $W/nfc_envpd.def -noblockage
load nfc_envpd
select top cell
expand
$STRAPFIX
select top cell
cd $W/out
save nfc_envpd
gds write nfc_envpd
drc euclidean on
drc style drc(full)
drc check
drc catchup
puts "DRCCOUNT [drc list count total]"
set fd [open drc.txt w]
puts \$fd [drc listall why]
close \$fd
lef write nfc_envpd_hide -hide
quit -noprompt
T
magic -dnull -noconsole -rcfile $RC mag.tcl > out/mag.log 2>&1
grep DRCCOUNT out/mag.log
cp out/mag.log out/mag.log.keep 2>/dev/null || true
cd out
# extraction in a fresh session from the saved layout (extracting in the def-read session drops the resistors)
cat > ext.tcl <<T
addpath $W/cells
load nfc_envpd
select top cell
extract do local
extract all
ext2spice lvs
ext2spice -o nfc_envpd.lvs.spice
quit -noprompt
T
magic -dnull -noconsole -rcfile $RC ext.tcl > ext.log 2>&1
echo "lvs \"nfc_envpd.lvs.spice nfc_envpd\" \"nfc_envpd_lvs_ref.spice nfc_envpd\" $PDK_ROOT/sky130A/libs.tech/netgen/sky130A_setup.tcl nfc_envpd.lvs.out" > lvs.tcl
netgen -batch source lvs.tcl > lvs.log 2>&1
grep -E "^Final result" nfc_envpd.lvs.out | tail -1
python3 ../mklef.py nfc_envpd_hide.lef nfc_envpd.lef
${PY_GDS:-python3} ../add_prb.py nfc_envpd.gds nfc_envpd.lef     # needs gdstk
cp nfc_envpd.gds nfc_envpd.lef nfc_envpd.lvs.out nfc_envpd_lvs_ref.spice $HERE/
cp nfc_envpd.lvs.spice $HERE/nfc_envpd.ext.spice
{ grep DRCCOUNT mag.log; cat drc.txt; } > $HERE/nfc_envpd.drc.txt
# post-layout netlist with parasitic capacitance (for ../../ana corner runs: AFE_FILE=nfc_envpd_pexw.spice AFE_NAME=nfc_envpd_pexw)
cat > pex.tcl <<T
addpath $W/cells
load nfc_envpd
select top cell
extract do capacitance
extract do coupling
extract all
ext2spice hierarchy on
ext2spice scale off
ext2spice cthresh 0.05
ext2spice -f ngspice -o nfc_envpd_pex.spice
quit -noprompt
T
magic -dnull -noconsole -rcfile $RC pex.tcl > pex.log 2>&1
cp nfc_envpd_pex.spice $HERE/
python3 $HERE/mkpexw.py $HERE/nfc_envpd_pex.spice $HERE/nfc_envpd_pexw.spice
