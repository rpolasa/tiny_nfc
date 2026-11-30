# tiny_nfc - complete flow. Works inside iic-osic-tools (PDK_ROOT=/foss/pdks, PDK=sky130A)
# or any shell with ngspice, iverilog+cocotb, magic, netgen, klayout, LibreLane 3.0.x.
#
#   make model      Python system model (link budget, range table, plot)
#   make rtl        cocotb RTL regression (RF + emulation + pause corners)
#   make afe        AFE transient at typical corner (ngspice)
#   make corners    AFE PVT sweep (7 corners) -> analog/spice/corners.csv
#   make afe-ana    transistor-level AFE macro v4: layout generation, DRC, LVS, PEX (analog/layout/nfc_afe_ana)
#                   (v7 reuses the signed-off v4 GDS/LEF unchanged; rebuilding it is not part of the v7 flow)
#   make envpd      v7 envelope pause detector macro: layout, DRC, LVS, PEX (analog/layout/nfc_envpd)
#   make corners-v7 v7 PVT x amplitude sweep of both pause detectors (analog/ana/corners_v7.py)
#   make v7         everything with pass/fail gates: ./run_v7.sh (stops at the first failed gate)
#   make harden     LibreLane: synth, floorplan (TT analog 2x2 template), PnR, signoff
#   make gl         gate-level cocotb test on the hardened netlist
#   make submit     copy final GDS/LEF into gds/ lef/ for the TT custom_gds action
PDK_ROOT ?= /foss/pdks
PDK      ?= sky130A
MAGICRC  := $(PDK_ROOT)/$(PDK)/libs.tech/magic/$(PDK).magicrc
MAGIC    := magic -dnull -noconsole -rcfile $(MAGICRC)
TOP      := tt_um_rakesh_tiny_nfc
RUN      ?= final

.PHONY: model rtl afe-ana envpd corners-v7 harden gl submit v7 all
all: v7

model:
	cd model && python3 link_budget.py

rtl:
	$(MAKE) -C test
	$(MAKE) -C test TOP=yes

afe-ana:
	cd analog/layout/nfc_afe_ana && PDK_ROOT=$(PDK_ROOT) bash ./build.sh

envpd:
	cd analog/ana && python3 gen_nfc_envpd.py > nfc_envpd.spice
	cd analog/layout/nfc_envpd && PDK_ROOT=$(PDK_ROOT) bash ./build.sh

corners-v7:
	cd analog/ana && PDK_ROOT=$(PDK_ROOT) MODEL_LIB= python3 corners_v7.py

v7:
	./run_v7.sh 2>&1 | tee run_v7.log

harden:
	cd flow && librelane --manual-pdk --pdk-root $(PDK_ROOT) --run-tag $(RUN) --overwrite config.json

gl:
	$(MAKE) -C test GATES=yes RUN=$(RUN)
	$(MAKE) -C test TOP=yes GATES=yes RUN=$(RUN)

submit:
	cp flow/runs/$(RUN)/final/gds/$(TOP).gds gds/
	cp flow/runs/$(RUN)/final/lef/$(TOP).lef lef/
	cp flow/runs/$(RUN)/final/pnl/$(TOP).pnl.v gds/$(TOP).v
	@echo "gds/ and lef/ updated - commit and push; the TT 'gds' action runs precheck."
