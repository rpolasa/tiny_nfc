"""External LM across the tank at weak field: while lm=1 the pin carrier falls below the AFE threshold,
so the recovered clock stops. Shows what the tag's reply does in that case."""
import cocotb
from test_nfc import Reader, reset, txrx, iso, T, HP


class StallReader(Reader):
    async def cycles(self, ncyc, field_off_from=None, field_off_to=None):
        d = self.dut
        for _ in range(ncyc):
            v = d.lm.value
            lm_on = int(v) if v.is_resolvable else 0
            if lm_on and field_off_from is None:
                # carrier collapsed by the LM switch: no clock edge this cycle; AFE flags a pause
                d.pause.value = 1
                await T(2 * HP)
                self.lm_log.append((self.n, 1)); self.n += 1
            else:
                if field_off_from is None:
                    d.pause.value = 0
                await super().cycles(1, field_off_from, field_off_to)


@cocotb.test()
async def test_lm_stall(dut):
    rd = StallReader(dut, mode="RF", pause_len=30, t_det=3, rel=1, ring=0)
    await reset(dut, rd)
    after = await rd.send(iso.short_frame_bits(0x26))
    await rd.cycles(4000)
    log = rd.lm_log
    on = [c for c, v in log if v]
    first = on[0] if on else None
    stuck = len(on) and all(v for c, v in log if c >= first)
    dut._log.info(f"LM first on at cycle {first}, LM-on cycles in 4000: {len(on)}, LM stuck on: {bool(stuck)}")
    assert stuck, "expected the reply to freeze with LM on"
