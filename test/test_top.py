"""
Top-level (tt_um_rakesh_tiny_nfc v7) checks with a behavioural AFE stand-in (tb_top.v / stubs_top.v):
  * clock source (ui[0]): recovered carrier (stops in pauses) or clk pin (continuous)
  * pause source (uio[0]) and PSEL ({uio[6], uio[1]}): missing-pulse, envelope (internal / external
    threshold), OR; the unselected detector carries junk
  * FDT: the envelope detector's release lag is taken off the FDT automatically for PSEL 1 / 2
  * analog test-mux decode ({uio[7], uio[4:2]}, uio[5]) -> one-hot selects, forced off for PSEL 2
Full READ/WRITE sessions reuse the reader model of test_nfc.py.
"""
import os
import cocotb
from test_nfc import Reader, reset, txrx, full_session, with_crc, T, CL1, iso

GL = os.environ.get("GATES") == "yes"


def cfg(dut, clk_src=0, pause_src=0, psel=0, tm_sel=0, tm_byp=0, or_env=0):
    dut.clk_src.value, dut.pause_src.value, dut.psel.value = clk_src, pause_src, psel
    dut.tm_sel.value, dut.tm_byp.value, dut.or_env.value = tm_sel, tm_byp, or_env


async def short_session(dut, rd, tag, fdt_exp_off=None):
    await reset(dut, rd)
    r, fdt, lo = await txrx(rd, iso.short_frame_bits(0x26))
    assert r == [0x44, 0x00], f"{tag}: ATQA {r}"
    if fdt_exp_off is not None:
        assert abs(fdt - iso.fdt_cycles(lo) - fdt_exp_off) <= 1, f"{tag}: FDT {fdt} exp {iso.fdt_cycles(lo)}+{fdt_exp_off}"
    r, fdt, lo = await txrx(rd, iso.std_frame_bits([0x93, 0x20]))
    assert r == CL1, f"{tag}: CL1 {r}"
    r, fdt2, lo = await txrx(rd, iso.std_frame_bits(with_crc([0x93, 0x70] + CL1)))
    assert r == with_crc([0x04]), f"{tag}: SAK1 {r}"
    dut._log.info(f"{tag}: REQA/ATQA, ANTICOLL, SELECT CL1 OK  FDT={fdt}")
    return fdt


@cocotb.test()
async def test_top_rf_mpd(dut):
    """RF: carrier clock, missing-pulse detector (PSEL 0, default), full session."""
    cfg(dut)
    await full_session(dut, "RF-mpd", pause_len=34, t_det=4, rel=1, ring=8)


@cocotb.test()
async def test_top_rf_env(dut):
    """RF: carrier clock, envelope detector (PSEL 1), release 3 cycles late; 2 compensated."""
    cfg(dut, psel=1)
    await full_session(dut, "RF-env", pause_len=34, t_det=2, rel=3, ring=6)


@cocotb.test(skip=GL)
async def test_top_rf_env_ext_and_or(dut):
    """PSEL 2..4 (envelope: external reference, fixed low, fixed high), PSEL 5 (OR), PSEL 6/7 (MPD AND fixed envelope:
    weak field = envelope stuck at 1, strong field = both detectors)."""
    for ps in (2, 3, 4):
        cfg(dut, psel=ps)
        await short_session(dut, Reader(dut, mode="RF", pause_len=34, t_det=2, rel=3, ring=6), f"RF-env-psel{ps}")
    for ps in (5, 6, 7):
        for oe in (0, 1):
            cfg(dut, psel=ps, or_env=oe)
            await short_session(dut, Reader(dut, mode="RF", pause_len=34, t_det=4, rel=1, ring=8), f"RF-psel{ps}-{oe}")



@cocotb.test()
async def test_top_cont_env(dut):
    """v7 continuous clock (clk pin) + envelope detector pause, asynchronous to clk: full session."""
    cfg(dut, clk_src=1, psel=1)
    await full_session(dut, "CONT-env", pause_len=34, t_det=6, rel=3)


@cocotb.test(skip=GL)
async def test_top_cont_mpd(dut):
    """Continuous clock + missing-pulse detector pause (late detect, fast release)."""
    cfg(dut, clk_src=1, psel=0)
    await short_session(dut, Reader(dut, mode="CONT", pause_len=34, t_det=20, rel=1), "CONT-mpd")


@cocotb.test()
async def test_top_hybrid(dut):
    """Hybrid: carrier clock (stops in pauses) + pause from ui[1]; both AFE pause outputs stuck at 1."""
    cfg(dut, pause_src=1)
    await full_session(dut, "HYB", pause_len=34, t_det=1, rel=0, ring=8)


@cocotb.test()
async def test_top_emu(dut):
    """Emulation: clk pin + ui[1] (AFE clock and pauses are junk)."""
    cfg(dut, clk_src=1, pause_src=1)
    await short_session(dut, Reader(dut, mode="EMU", pause_len=34), "EMU")


@cocotb.test(skip=GL)
async def test_top_fdt_comp(dut):
    """FDT compensation: same reader timing, PSEL 0 vs PSEL 1 / 3 differ by ENV_FDT_COMP / FIX_FDT_COMP (2) cycles; PAUSE_SRC=1 none."""
    cfg(dut, clk_src=1, pause_src=1, psel=0)
    f0 = await short_session(dut, Reader(dut, mode="EMU", pause_len=34), "EMU-psel0")
    cfg(dut, clk_src=1, pause_src=1, psel=1)
    f1 = await short_session(dut, Reader(dut, mode="EMU", pause_len=34), "EMU-psel1")
    assert f0 == f1, f"PAUSE_SRC=1 must not apply the envelope compensation ({f0} vs {f1})"
    cfg(dut, clk_src=1, pause_src=0, psel=0)
    g0 = await short_session(dut, Reader(dut, mode="CONT", pause_len=34, t_det=4, rel=1), "CONT-psel0")
    cfg(dut, clk_src=1, pause_src=0, psel=1)
    g1 = await short_session(dut, Reader(dut, mode="CONT", pause_len=34, t_det=4, rel=1), "CONT-psel1")
    assert g0 - g1 == 2, f"envelope FDT compensation (adaptive) {g0} -> {g1}"
    cfg(dut, clk_src=1, pause_src=0, psel=3)
    g3 = await short_session(dut, Reader(dut, mode="CONT", pause_len=34, t_det=4, rel=1), "CONT-psel3")
    assert g0 - g3 == 2, f"envelope FDT compensation (fixed) {g0} -> {g3}"
    dut._log.info(f"FDT compensation: PSEL0 {g0}, PSEL1 {g1}, PSEL3 {g3} (same pause timing)")


@cocotb.test()
async def test_top_testmux_decode(dut):
    """{uio[7], uio[4:2]} / uio[5] -> tm_s1..11 one-hot, tm_buf / tm_byp; 0 and 12..15 off; all off in PSEL 2;
    threshold-source one-hot th_ad / th_fl / th_fh for every PSEL."""
    dut.rst_n.value = 0; dut.clk.value = 0; dut.pause.value = 0
    dut.uid_cfg.value = 5; dut.fdt_trim.value = 0
    ana, env = dut.dut.u_ana, dut.dut.u_env
    n = 0
    for psel in range(8):
        for byp in (0, 1):
            for sel in range(16):
                cfg(dut, psel=psel, tm_sel=sel, tm_byp=byp)
                await T(5)
                on = 1 <= sel <= 11 and psel != 2
                s = [int(getattr(ana, f"tm_s{k}").value) for k in range(1, 8)]
                exp = [1 if (on and (k == sel or (k == 7 and sel >= 7))) else 0 for k in range(1, 8)]
                assert s == exp, f"psel {psel} sel {sel}: afe tm_s {s}"
                e = [int(getattr(env, f"s_{n_}").value) for n_ in ("env", "thr", "vz", "thl", "ecmp")]
                exp_e = [1 if (on and sel == 7 + i) else 0 for i in range(5)]
                assert e == exp_e, f"psel {psel} sel {sel}: env sub-select {e}"
                assert int(ana.tm_buf.value) == (1 if on and not byp else 0), f"tm_buf psel {psel} sel {sel} byp {byp}"
                assert int(ana.tm_byp.value) == (1 if on and byp else 0), f"tm_byp psel {psel} sel {sel} byp {byp}"
                assert int(env.thr_ext.value) == (1 if psel == 2 else 0)
                fl, fh = int(env.th_fl.value), int(env.th_fh.value)
                assert (fl, fh, int(env.th_ad.value)) == (int(psel in (3, 6)), int(psel in (4, 7)), int(psel not in (3, 4, 6, 7))), f"th sel psel {psel}"
                n += 1
    dut._log.info(f"test-mux decode: {n}/{n} combinations OK")
