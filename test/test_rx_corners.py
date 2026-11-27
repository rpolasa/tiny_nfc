"""RF-mode decode at the analog extremes found in the AFE corner review.
pause_len = reader field-off length (carrier cycles), ring = clock cycles that continue into the
pause (ring-down / slow fall), t_det = cycles from the last edge to pause_out (timer),
rel = cycles from the first new edge to pause_out release. Clock-less cycles P = pause_len - ring."""
import os, json, random
import cocotb
from test_nfc import Reader, reset, txrx, CL1, iso

CASES = json.loads(os.environ.get("RX_CASES", "[[28,0,3,1],[41,0,6,1]]"))


@cocotb.test()
async def test_rx_corner_grid(dut):
    random.seed(1)
    for pl, ring, tdet, rel in CASES:
        rd = Reader(dut, mode="RF", pause_len=pl, t_det=tdet, rel=rel, ring=ring, jitter=0)
        await reset(dut, rd)
        r, fdt, lo = await txrx(rd, iso.short_frame_bits(0x26))
        assert r == [0x44, 0x00], f"case {pl},{ring},{tdet},{rel}: ATQA {r}"
        r, fdt, lo = await txrx(rd, iso.std_frame_bits([0x93, 0x20]))
        assert r == CL1, f"case {pl},{ring},{tdet},{rel}: CL1 {r}"
        dut._log.info(f"pause_len={pl} ring={ring} P={pl - ring} t_det={tdet} rel={rel}: ATQA+ANTICOLL OK, FDT={fdt}")
