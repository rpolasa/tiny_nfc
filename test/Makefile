# cocotb testbench for the NFC tag
#   make                 RTL: nfc_core (RF-mode clock gating + emulation mode + pause corners)
#   make GATES=yes RUN=final   gate level: hardened tt_um netlist, emulation mode
SIM ?= icarus
TOPLEVEL_LANG = verilog
SRC_DIR = $(PWD)/../src
PDK_ROOT ?= /foss/pdks
RUN ?= final
ifeq ($(GATES),yes)
VERILOG_SOURCES = $(PDK_ROOT)/sky130A/libs.ref/sky130_fd_sc_hd/verilog/primitives.v \
                  $(PDK_ROOT)/sky130A/libs.ref/sky130_fd_sc_hd/verilog/sky130_fd_sc_hd.v \
                  $(PWD)/stubs_gl.v \
                  $(PWD)/../flow/runs/$(RUN)/final/nl/tt_um_rakesh_tiny_nfc.nl.v \
                  $(PWD)/tb_gl.v
COMPILE_ARGS += -DFUNCTIONAL -DUNIT_DELAY=\#1 -DSIM
else
VERILOG_SOURCES = $(SRC_DIR)/nfc_rx.v $(SRC_DIR)/nfc_tx.v $(SRC_DIR)/nfc_core.v $(PWD)/tb_core.v
endif
COCOTB_TOPLEVEL = tb_core
COCOTB_TEST_MODULES = test_nfc
# cocotb 1.9 names
TOPLEVEL = tb_core
MODULE = test_nfc
COMPILE_ARGS += -g2012
ifeq ($(WAVES),1)
COMPILE_ARGS += -DWAVES
endif
include $(shell cocotb-config --makefiles)/Makefile.sim
