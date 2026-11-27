# tiny_nfc - complete flow. Works inside iic-osic-tools (PDK_ROOT=/foss/pdks, PDK=sky130A)
# or any shell with ngspice, iverilog+cocotb, magic, netgen, klayout, LibreLane 3.0.x.
#
#   make model      Python system model (link budget, range table, plot)
#   make rtl        cocotb RTL regression (RF + emulation + pause corners)
#   make afe        AFE transient at typical corner (ngspice)
#   make corners    AFE PVT sweep (7 corners) -> analog/spice/corners.csv
#   make macros     passive macros (poly R, MIM C): magic gen + DRC + GDS/LEF/SPICE
#   make lvs-macros netgen LVS of the macros against their schematics
#   make afe-ana    transistor-level AFE macro: layout generation, DRC, LVS, PEX (analog/layout/nfc_afe_ana)
#   make harden     LibreLane: synth, floorplan (TT analog 2x2 template), PnR, signoff
#   make gl         gate-level cocotb test on the hardened netlist
#   make submit     copy final GDS/LEF into gds/ lef/ for the TT custom_gds action
PDK_ROOT ?= /foss/pdks
PDK      ?= sky130A
MAGICRC  := $(PDK_ROOT)/$(PDK)/libs.tech/magic/$(PDK).magicrc
MAGIC    := magic -dnull -noconsole -rcfile $(MAGICRC)
TOP      := tt_um_rakesh_tiny_nfc
RUN      ?= final

.PHONY: model rtl afe afe-ana corners macros lvs-macros harden gl submit all
all: model rtl macros harden submit

model:
	cd model && python3 link_budget.py

rtl:
	$(MAKE) -C test
	$(MAKE) -C test TOP=yes

afe-ana:
	cd analog/layout/nfc_afe_ana && PDK_ROOT=$(PDK_ROOT) ./build.sh

afe:
	cd analog/spice && sed -i 's#^.lib .*sky130.lib.spice#.lib $(PDK_ROOT)/$(PDK)/libs.tech/ngspice/sky130.lib.spice#' corner.inc && ngspice -b tb_afe.spice

corners:
	cd analog/spice && PDK_ROOT=$(PDK_ROOT) python3 corners.py

macros:
	cd analog/layout && { mkdir -p .old; mv -f *.mag *.ext *.gds *.lef *.spice .old/ 2>/dev/null; true; } && $(MAGIC) mk_macros.tcl && $(MAGIC) export_macros.tcl && python3 add_prb.py nfc_res320k nfc_cap1p && grep -q "SIZE 28.560 BY 26.800" nfc_cap1p.lef

lvs-macros:
	cd analog/layout && for c in nfc_res320k nfc_cap1p; do \
	  netgen -batch lvs "$$c.spice $$c" "../spice/nfc_afe.spice $$c" $(PDK_ROOT)/$(PDK)/libs.tech/netgen/$(PDK)_setup.tcl $$c.lvs.out; done

harden:
	cd flow && librelane --manual-pdk --pdk-root $(PDK_ROOT) --run-tag $(RUN) --overwrite config.json

gl:
	$(MAKE) -C test GATES=yes RUN=$(RUN)
	$(MAKE) -C test TOP=yes GATES=yes RUN=$(RUN)

submit:
	cp flow/runs/$(RUN)/final/gds/$(TOP).gds gds/
	cp flow/runs/$(RUN)/final/lef/$(TOP).lef lef/
	@echo "gds/ and lef/ updated - commit and push; the TT 'gds' action runs precheck."
