"""
cocotb verification of nfc_core with a bit-accurate ISO 14443A reader model.

The carrier is simulated cycle by cycle. Two physical modes are modelled:
  RF  : the recovered clock STOPS during pauses; the AFE pause flag rises
        T_DET cycles after the carrier disappears and falls REL cycles after it
        returns (missing-pulse detector behaviour). Ring-down shortens the
        clock-less time (modelled by RING cycles of clock that continue into
        the pause).
  EMU : clock free-running, pause pin = carrier off (TT-board/FPGA emulation).
"""
import os, sys, random
import cocotb
from cocotb.triggers import Timer

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "model"))
import iso14443a as iso

HP = 36.873  # half period ns (13.56 MHz)


_TUNIT = "unit" if int(cocotb.__version__.split(".")[0]) >= 2 else "units"


def T(ns):
    """Timer compatible with cocotb 1.9 (units=) and 2.x (unit=), chosen once at import."""
    return Timer(ns, **{_TUNIT: "ns"})


class Reader:
    def __init__(self, dut, mode="RF", pause_len=32, t_det=4, rel=1, ring=0, jitter=0):
        self.dut, self.mode = dut, mode
        self.pause_len, self.t_det, self.rel, self.ring, self.jitter = pause_len, t_det, rel, ring, jitter
        self.n = 0                 # carrier cycle index
        self.lm_log = []           # (cycle, lm)

    async def cycles(self, ncyc, field_off_from=None, field_off_to=None):
        """Advance ncyc carrier cycles; field off for cycles in [from, to)."""
        d = self.dut
        for _ in range(ncyc):
            n = self.n
            off = field_off_from is not None and field_off_from <= n < field_off_to
            if self.mode == "EMU":
                d.pause.value = 1 if off else 0
                d.clk.value = 1
                await T(HP)
                d.clk.value = 0
                await T(HP)
            else:
                # clock present unless inside the pause (minus ring-down cycles)
                clk_on = (not off) or (n - field_off_from < self.ring)
                if off:
                    p = (n - field_off_from) >= self.ring + self.t_det
                else:
                    p = (field_off_to is not None and field_off_from is not None
                         and field_off_to <= n < field_off_to + self.rel
                         and int(d.pause.value) == 1)
                d.pause.value = 1 if p else 0
                if clk_on:
                    d.clk.value = 1
                    await T(HP)
                    d.clk.value = 0
                    await T(HP)
                else:
                    await T(2 * HP)
            v = d.lm.value
            self.lm_log.append((n, int(v) if v.is_resolvable else 0))
            self.n += 1

    async def send(self, bits):
        """Transmit a frame (list of bits) with modified Miller pauses; return
        cycle index of the end of the last pause."""
        pauses, total = iso.miller_pauses(bits, pause_len=0, start=0)
        t0 = self.n
        last_end = None
        for (ps, _) in pauses:
            pl = self.pause_len + (random.randint(-self.jitter, self.jitter) if self.jitter else 0)
            a, b = t0 + ps, t0 + ps + pl
            if self.n < a:
                await self.cycles(a - self.n)
            await self.cycles(b - a, a, b)
            # release window after the pause
            await self.cycles(self.rel + 1, a, b)
            last_end = b
        await self.cycles(max(0, t0 + total - self.n))
        return last_end

    async def receive(self, after, timeout=3000):
        """Run until the tag response is complete. Returns (raw bits, fdt cycles)."""
        start_idx = len(self.lm_log)
        await self.cycles(timeout)
        # wait while the tag is still transmitting (lm activity in the last 300 cycles)
        while any(v for (_, v) in self.lm_log[-300:]):
            await self.cycles(256)
        log = self.lm_log[start_idx:]
        rises = [c for (c, v), (_, pv) in zip(log[1:], log[:-1]) if v and not pv]
        if not rises:
            return None, None
        t_sof = rises[0]
        fdt = t_sof - after
        lm = dict(self.lm_log)
        bits = []
        k = 0
        while True:
            base = t_sof + 128 * k
            h1 = any(lm.get(base + i, 0) for i in range(64))
            h2 = any(lm.get(base + 64 + i, 0) for i in range(64))
            if h1 and not h2:
                bits.append(1)
            elif h2 and not h1:
                bits.append(0)
            else:
                break
            k += 1
        assert bits and bits[0] == 1, "missing SOF"
        return bits[1:], fdt


def deframe(bits, first_bit=0, short4=False):
    """Tag response raw bits -> bytes (checks odd parity)."""
    if short4:
        assert len(bits) == 4, f"expected 4-bit frame, got {len(bits)}"
        return [sum(b << i for i, b in enumerate(bits))]
    out, i, pos = [], 0, first_bit
    cur = 0
    while i < len(bits):
        if pos == 8:
            assert bits[i] == iso.odd_parity(cur), "parity error in tag response"
            out.append(cur); cur = 0; pos = 0
        else:
            cur |= bits[i] << pos
            pos += 1
        i += 1
    assert pos == 0, f"trailing bits {pos}"
    return out


def with_crc(data):
    return data + iso.crc_a(data)


async def reset(dut, rd):
    dut.rst_n.value = 0
    dut.pause.value = 0
    dut.uid_cfg.value = 0x5
    dut.fdt_trim.value = int(os.environ.get("FDT_TRIM", "0"))
    await rd.cycles(10)
    dut.rst_n.value = 1
    await rd.cycles(200)


UID = [0x00, 0x54, 0x54, 0x4E, 0x46, 0x43, 0x35]
CL1 = [0x88, UID[0], UID[1], UID[2], 0x88 ^ UID[0] ^ UID[1] ^ UID[2]]
CL2 = [UID[3], UID[4], UID[5], UID[6], UID[3] ^ UID[4] ^ UID[5] ^ UID[6]]


async def txrx(rd, bits, **kw):
    end = await rd.send(bits)
    last_one = bits[-1] == 1
    raw, fdt = await rd.receive(end)
    if raw is None:
        return None, None, last_one
    return deframe(raw, **kw), fdt, last_one


def check_fdt(fdt, last_one, tol=1):
    exp = iso.fdt_cycles(last_one)
    assert abs(fdt - exp) <= tol, f"FDT {fdt} != {exp} (+-{tol})"


async def full_session(dut, mode, **kw):
    rd = Reader(dut, mode=mode, **kw)
    await reset(dut, rd)
    tol = int(os.environ.get("FDT_TOL", "64"))
    log = dut._log

    r, fdt, lo = await txrx(rd, iso.short_frame_bits(0x26))
    assert r == [0x44, 0x00], f"ATQA {r}"
    check_fdt(fdt, lo, tol); log.info(f"[{mode}] REQA -> ATQA {r}  FDT={fdt} (exp {iso.fdt_cycles(lo)})")

    r, fdt, lo = await txrx(rd, iso.std_frame_bits([0x93, 0x20]))
    assert r == CL1, f"CL1 {r}"; check_fdt(fdt, lo, tol)
    log.info(f"[{mode}] ANTICOLL CL1 -> {[hex(x) for x in r]} FDT={fdt}")

    r, fdt, lo = await txrx(rd, iso.std_frame_bits(with_crc([0x93, 0x70] + CL1)))
    assert r == with_crc([0x04]), f"SAK1 {r}"; check_fdt(fdt, lo, tol)

    r, fdt, lo = await txrx(rd, iso.std_frame_bits([0x95, 0x20]))
    assert r == CL2, f"CL2 {r}"

    r, fdt, lo = await txrx(rd, iso.std_frame_bits(with_crc([0x95, 0x70] + CL2)))
    assert r == with_crc([0x00]), f"SAK2 {r}"
    assert int(dut.state.value) == 3
    log.info(f"[{mode}] SELECT CL2 -> SAK 00, state ACTIVE")

    mem = iso.default_memory(UID)
    for page in (0, 4, 14):
        r, fdt, lo = await txrx(rd, iso.std_frame_bits(with_crc([0x30, page])))
        exp = [mem[(page * 4 + i) % 64] for i in range(16)]
        assert r == with_crc(exp), f"READ {page}: {r} vs {exp}"
        check_fdt(fdt, lo, tol)
        log.info(f"[{mode}] READ {page} OK  FDT={fdt}")

    # WRITE page 5 then read back
    r, fdt, lo = await txrx(rd, iso.std_frame_bits(with_crc([0xA2, 5, 0xDE, 0xAD, 0xBE, 0xEF])), short4=True)
    assert r == [0x0A], f"WRITE ACK {r}"
    r, _, _ = await txrx(rd, iso.std_frame_bits(with_crc([0x30, 4])))
    assert r[4:8] == [0xDE, 0xAD, 0xBE, 0xEF], f"readback {r}"
    # WRITE to UID page / CC page -> NAK
    for pg in (0, 3):
        r, _, _ = await txrx(rd, iso.std_frame_bits(with_crc([0xA2, pg, 1, 2, 3, 4])), short4=True)
        assert r == [0x00], f"NAK page {pg}: {r}"
    # last data page (15) is writable in the 48-byte RW build; READ 15 rolls over to pages 0..2
    r, _, _ = await txrx(rd, iso.std_frame_bits(with_crc([0xA2, 15, 0x11, 0x22, 0x33, 0x44])), short4=True)
    assert r == [0x0A], f"WRITE 15 {r}"
    r, _, _ = await txrx(rd, iso.std_frame_bits(with_crc([0x30, 15])))
    assert r[0:4] == [0x11, 0x22, 0x33, 0x44] and r[4:8] == mem[0:4], f"READ 15 rollover {r}"
    # page 10 (middle of the RW area)
    r, _, _ = await txrx(rd, iso.std_frame_bits(with_crc([0xA2, 10, 0xA5, 0x5A, 0xC3, 0x3C])), short4=True)
    assert r == [0x0A], f"WRITE 10 {r}"
    r, _, _ = await txrx(rd, iso.std_frame_bits(with_crc([0x30, 8])))
    assert r[8:12] == [0xA5, 0x5A, 0xC3, 0x3C], f"readback 10 {r}"
    # lock page 5 (lock0 bit5) and page 12 (lock1 bit4), then try to write -> NAK; page 13 still writable
    r, _, _ = await txrx(rd, iso.std_frame_bits(with_crc([0xA2, 2, 0, 0, 0x20, 0x10])), short4=True)
    assert r == [0x0A]
    r, _, _ = await txrx(rd, iso.std_frame_bits(with_crc([0x30, 2])))
    assert r[2:4] == [0x20, 0x10], f"lock bytes {r}"
    for pg, exp in ((5, 0x00), (12, 0x00), (13, 0x0A)):
        r, _, _ = await txrx(rd, iso.std_frame_bits(with_crc([0xA2, pg, 1, 2, 3, 4])), short4=True)
        assert r == [exp], f"page {pg} after lock: {r}"
    # out of range page (16): WRITE and READ -> NAK
    r, _, _ = await txrx(rd, iso.std_frame_bits(with_crc([0xA2, 16, 1, 2, 3, 4])), short4=True)
    assert r == [0x00], f"WRITE 16 {r}"
    r, _, _ = await txrx(rd, iso.std_frame_bits(with_crc([0x30, 16])), short4=True)
    assert r == [0x00], f"READ 16 {r}"
    log.info(f"[{mode}] WRITE / ACK / NAK / lock0+lock1 / 48-byte RW area / page 16 NAK OK")

    # CRC error -> silence
    bad = with_crc([0x30, 4]); bad[-1] ^= 1
    r, _, _ = await txrx(rd, iso.std_frame_bits(bad))
    assert r is None, "tag answered a bad-CRC frame"

    # HLTA -> silence, REQA ignored, WUPA answered
    r, _, _ = await txrx(rd, iso.std_frame_bits(with_crc([0x50, 0x00])))
    assert r is None and int(dut.state.value) == 4
    r, _, _ = await txrx(rd, iso.short_frame_bits(0x26))
    assert r is None, "REQA answered in HALT"
    r, _, _ = await txrx(rd, iso.short_frame_bits(0x52))
    assert r == [0x44, 0x00]
    log.info(f"[{mode}] HLTA / REQA-ignored / WUPA OK")

    # bit-oriented anticollision: SEL, NVB=0x35 (2 bytes + 5 bits), send CT + 5 bits of UID0
    k = 8 + 5
    uidbits = []
    for i in range(k):
        uidbits.append((CL1[i // 8] >> (i % 8)) & 1)
    frame = iso.std_frame_bits([0x93, 0x35]) + uidbits[:8] + [iso.odd_parity(CL1[0])] + uidbits[8:]
    end = await rd.send(frame)
    raw, fdt = await rd.receive(end)
    rb = deframe(raw, first_bit=5)
    exp = [CL1[1]] + CL1[2:]
    assert rb == exp, f"split anticollision {rb} vs {exp}"
    log.info(f"[{mode}] bit-split anticollision (NVB=0x35) OK")

    # unsupported command in ACTIVE (GET_VERSION 0x60) -> silence, back to HALT
    r, _, _ = await txrx(rd, iso.std_frame_bits(with_crc([0x93, 0x70] + CL1)))
    r, _, _ = await txrx(rd, iso.std_frame_bits(with_crc([0x95, 0x70] + CL2)))
    assert int(dut.state.value) == 3
    r, _, _ = await txrx(rd, iso.std_frame_bits(with_crc([0x60])))
    # the tag was woken from HALT (WUPA), so an error returns it to HALT (ISO 14443-3)
    assert r is None and int(dut.state.value) == 4, f"unsupported cmd {r} state {int(dut.state.value)}"
    log.info(f"[{mode}] unsupported command -> silent, back to HALT OK")


GL = os.environ.get("GATES") == "yes"


@cocotb.test(skip=GL)
async def test_rf_mode(dut):
    await full_session(dut, "RF", pause_len=34, t_det=4, rel=1, ring=8)


@cocotb.test()
async def test_emu_mode(dut):
    await full_session(dut, "EMU", pause_len=34)


@cocotb.test(skip=GL)
async def test_rf_pause_corners(dut):
    """Shortest / longest pauses with heavy ring-down and slow MPD release."""
    for pl, ring, tdet, rel in [(28, 0, 2, 1), (41, 20, 8, 3), (28, 18, 8, 3), (41, 0, 2, 1)]:
        rd = Reader(dut, mode="RF", pause_len=pl, t_det=tdet, rel=rel, ring=ring, jitter=0)
        await reset(dut, rd)
        r, fdt, lo = await txrx(rd, iso.short_frame_bits(0x26))
        assert r == [0x44, 0x00], f"corner {pl},{ring}: ATQA {r}"
        r, fdt, lo = await txrx(rd, iso.std_frame_bits([0x93, 0x20]))
        assert r == CL1, f"corner {pl},{ring}: CL1 {r}"
        dut._log.info(f"pause={pl} ring={ring} tdet={tdet} rel={rel}: OK  FDT={fdt} exp={iso.fdt_cycles(lo)}")
