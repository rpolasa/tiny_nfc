"""
Top-level (tt_um_rakesh_tiny_nfc) checks with behavioural AFE stand-ins (tb_top.v / stubs_top.v):
  * AFE select (uio[1]): the core runs from the selected AFE; the other one carries junk
  * hybrid mode (uio[0]): AFE clock + external pause on ui[1]; the AFE pause output is stuck at 1
  * emulation mode (ui[0]) through the top-level muxes
  * analog test-mux decode (uio[4:2], uio[5]) -> one-hot selects + buffer / bypass enables
Full READ/WRITE sessions reuse the reader model of test_nfc.py.
"""
import os
import cocotb
from test_nfc import Reader, reset, txrx, full_session, with_crc, T, CL1, iso

GL = os.environ.get("GATES") == "yes"


def cfg(dut, mode=0, hybrid=0, afe_sel=0, tm_sel=0, tm_byp=0):
    dut.mode.value, dut.hybrid.value, dut.afe_sel.value = mode, hybrid, afe_sel
    dut.tm_sel.value, dut.tm_byp.value = tm_sel, tm_byp


async def short_session(dut, rd, tag):
    await reset(dut, rd)
    r, fdt, lo = await txrx(rd, iso.short_frame_bits(0x26))
    assert r == [0x44, 0x00], f"{tag}: ATQA {r}"
    r, fdt, lo = await txrx(rd, iso.std_frame_bits([0x93, 0x20]))
    assert r == CL1, f"{tag}: CL1 {r}"
    r, fdt, lo = await txrx(rd, iso.std_frame_bits(with_crc([0x93, 0x70] + CL1)))
    assert r == with_crc([0x04]), f"{tag}: SAK1 {r}"
    dut._log.info(f"{tag}: REQA/ATQA, ANTICOLL, SELECT CL1 OK  FDT={fdt}")


@cocotb.test()
async def test_top_rf_analog_afe(dut):
    """RF mode, transistor-level AFE selected (default), full session."""
    cfg(dut, afe_sel=0)
    await full_session(dut, "RF-ana", pause_len=34, t_det=4, rel=1, ring=8)


@cocotb.test(skip=GL)
async def test_top_rf_stdcell_afe(dut):
    """RF mode, standard-cell AFE selected; the analog AFE outputs carry junk.
    (RTL only: at gate level the std-cell AFE is flattened into cells whose analog behaviour has no digital model.)"""
    cfg(dut, afe_sel=1)
    await short_session(dut, Reader(dut, mode="RF", pause_len=34, t_det=4, rel=1, ring=8), "RF-sc")


@cocotb.test()
async def test_top_hybrid(dut):
    """Hybrid: AFE clock (stops in pauses) + pause from ui[1]; AFE pause output stuck at 1."""
    for sel in ((0,) if GL else (0, 1)):
        cfg(dut, hybrid=1, afe_sel=sel)
        if sel == 0:
            await full_session(dut, "HYB-ana", pause_len=34, t_det=1, rel=0, ring=8)
        else:
            await short_session(dut, Reader(dut, mode="RF", pause_len=34, t_det=1, rel=0, ring=8), "HYB-sc")


@cocotb.test()
async def test_top_emu(dut):
    """Emulation mode through the top-level muxes (AFE clocks are junk)."""
    cfg(dut, mode=1)
    await short_session(dut, Reader(dut, mode="EMU", pause_len=34), "EMU")


@cocotb.test()
async def test_top_testmux_decode(dut):
    """uio[4:2] / uio[5] -> tm_s1..7 one-hot, tm_buf / tm_byp (0 = all off)."""
    dut.rst_n.value = 0; dut.clk.value = 0; dut.pause.value = 0
    dut.uid_cfg.value = 5; dut.fdt_trim.value = 0
    ana = dut.dut.u_ana
    for byp in (0, 1):
        for sel in range(8):
            cfg(dut, tm_sel=sel, tm_byp=byp)
            await T(5)
            s = [int(getattr(ana, f"tm_s{k}").value) for k in range(1, 8)]
            exp = [1 if k == sel else 0 for k in range(1, 8)]
            assert s == exp, f"sel {sel}: tm_s {s}"
            assert int(ana.tm_buf.value) == (1 if sel and not byp else 0), f"tm_buf sel {sel} byp {byp}"
            assert int(ana.tm_byp.value) == (1 if sel and byp else 0), f"tm_byp sel {sel} byp {byp}"
    dut._log.info("test-mux decode: 16/16 combinations OK")
