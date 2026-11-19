"""
pio_sim.py - cycle-accurate model of RP2040/RP2350 PIO state machines, enough for the tiny_nfc programs.

It executes the *assembled machine code* (the .pio.h files written by pioasm), one clk_sys cycle per
step, with:
  * instruction delays, stalls (WAIT, blocking PULL/PUSH, autopull/autopush on empty/full FIFOs)
  * 4-deep FIFOs (8 when joined), autopull / autopush, shift direction, thresholds
  * JMP conditions incl. pin / !OSRE, WAIT gpio / pin / irq (irq cleared on wake), IRQ set / clear
  * SET / OUT / MOV to pins, MOV/IN/OUT between scratch registers, PULL noblock (copies X) / ifempty
  * GPIO: 2-flop input synchroniser (inputs seen 2 cycles late), outputs registered (visible next cycle)
  * IRQ flags written at the end of the cycle (seen by other SMs the next cycle)
Not modelled (not used by the programs): side-set, EXEC via OUT/MOV, status selection, pindirs.
"""
import re

MASK32 = 0xFFFFFFFF


def load_pioasm_header(path):
    """Parse a pioasm c-sdk header -> {program: dict(code, wrap_target, wrap, labels)}."""
    txt = open(path).read()
    progs = {}
    for m in re.finditer(r"static const uint16_t (\w+)_program_instructions\[\] = \{(.*?)\};", txt, re.S):
        name = m.group(1)
        code = [int(x, 16) for x in re.findall(r"0x[0-9a-fA-F]{4}", m.group(2))]
        wt = int(re.search(rf"#define {name}_wrap_target (\d+)", txt).group(1))
        wr = int(re.search(rf"#define {name}_wrap (\d+)", txt).group(1))
        labels = {k: int(v) for k, v in re.findall(rf"#define {name}_offset_(\w+) (\d+)u?", txt)}
        progs[name] = dict(code=code, wrap_target=wt, wrap=wr, labels=labels)
    return progs


class GPIO:
    """Nets with registered outputs and 2-cycle input synchronisers. `links` maps an input pin to the
    output pin that drives it (jumper wire)."""

    def __init__(self, links=None):
        self.out = [0] * 48           # value driven at the end of the previous cycle
        self.nxt = {}                 # writes in the current cycle
        self.hist = [[0] * 48, [0] * 48, [0] * 48]
        self.links = dict(links or {})
        self.ext = {}                 # externally forced pins (pin -> value)

    def pad(self, p):
        if p in self.ext:
            return self.ext[p]
        src = self.links.get(p, p)
        return self.out[src]

    def _s(self, p):
        """Value seen by the PIO in this cycle (pad value two cycles ago: 2-flop synchroniser)."""
        return self.hist[0][p]

    def write(self, p, v):
        self.nxt[p] = v & 1

    def tick(self):
        for p, v in self.nxt.items():
            self.out[p] = v
        self.nxt.clear()
        snap = [self.pad(p) for p in range(48)]
        # hist[0] is what the PIO samples next cycle: pad value 2 cycles ago
        self.hist = [self.hist[1], self.hist[2], snap]


class SM:
    def __init__(self, pio, idx, prog, offset=0):
        self.pio, self.idx = pio, idx
        self.base = offset
        self.code = prog["code"]
        for i, c in enumerate(self.code):
            if c >> 13 == 0:                                # relocate JMP targets like pio_add_program
                c = (c & ~0x1F) | ((c + offset) & 0x1F)
            pio.imem[offset + i] = c
        self.wrap_target = offset + prog["wrap_target"]
        self.wrap = offset + prog["wrap"]
        self.labels = {k: offset + v for k, v in prog["labels"].items()}
        self.pc = offset
        self.x = self.y = 0
        self.isr = self.osr = 0
        self.isr_cnt = 0
        self.osr_cnt = 32
        self.delay = 0
        self.enabled = False
        # config
        self.in_base = 0
        self.out_base, self.out_count = 0, 1
        self.set_base, self.set_count = 0, 1
        self.jmp_pin = 0
        self.autopull = self.autopush = False
        self.pull_thresh = self.push_thresh = 32
        self.out_shift_right = self.in_shift_right = True
        self.tx_depth = self.rx_depth = 4
        self.txf, self.rxf = [], []
        self.stalled_cycles = 0

    def join_tx(self):
        self.tx_depth, self.rx_depth = 8, 0

    def jump(self, label):
        self.pc = self.labels[label] if isinstance(label, str) else self.base + label

    # ---------------------------------------------------------------- helpers
    def _pins_in(self, n):
        g = self.pio.gpio
        v = 0
        for i in range(n):
            v |= g._s((self.in_base + i) % 32) << i
        return v

    def _write_pins(self, base, count, val):
        for i in range(count):
            self.pio.gpio.write((base + i) % 32, (val >> i) & 1)

    def _push(self, block):
        if len(self.rxf) >= self.rx_depth:
            if block:
                return False
            self.isr, self.isr_cnt = 0, 0           # noblock on full: data dropped
            return True
        self.rxf.append(self.isr)
        self.isr, self.isr_cnt = 0, 0
        return True

    def _pull(self, block):
        if not self.txf:
            if block:
                return False
            self.osr, self.osr_cnt = self.x, 0
            return True
        self.osr, self.osr_cnt = self.txf.pop(0), 0
        return True

    def _out_bits(self, n):
        n = n or 32
        if self.out_shift_right:
            v = self.osr & ((1 << n) - 1) if n < 32 else self.osr
            self.osr = (self.osr >> n) if n < 32 else 0
        else:
            v = (self.osr >> (32 - n)) & ((1 << n) - 1)
            self.osr = (self.osr << n) & MASK32 if n < 32 else 0
        self.osr_cnt = min(32, self.osr_cnt + n)
        return v

    def _in_bits(self, v, n):
        n = n or 32
        v &= (1 << n) - 1 if n < 32 else MASK32
        if self.in_shift_right:
            self.isr = ((self.isr >> n) | (v << (32 - n))) & MASK32 if n < 32 else v
        else:
            self.isr = ((self.isr << n) | v) & MASK32 if n < 32 else v
        self.isr_cnt = min(32, self.isr_cnt + n)

    def _advance(self):
        self.pc = self.wrap_target if self.pc == self.wrap else (self.pc + 1) % 32

    # ---------------------------------------------------------------- one clock
    def step(self):
        if not self.enabled:
            return
        if self.delay:
            self.delay -= 1
            return
        ins = self.pio.imem[self.pc]
        op = ins >> 13
        dly = (ins >> 8) & 0x1F
        a = (ins >> 5) & 7
        b = ins & 0x1F
        nxt = None
        done = True
        if op == 0:                                         # JMP
            c = a
            if c == 0:
                t = True
            elif c == 1:
                t = self.x == 0
            elif c == 2:
                t = self.x != 0
                self.x = (self.x - 1) & MASK32
            elif c == 3:
                t = self.y == 0
            elif c == 4:
                t = self.y != 0
                self.y = (self.y - 1) & MASK32
            elif c == 5:
                t = self.x != self.y
            elif c == 6:
                t = self.pio.gpio._s(self.jmp_pin) == 1
            else:
                t = self.osr_cnt < self.pull_thresh
            if t:
                nxt = b
        elif op == 1:                                       # WAIT
            pol, src, idx = (ins >> 7) & 1, (ins >> 5) & 3, ins & 0x1F
            if src == 0:
                done = self.pio.gpio._s(idx) == pol
            elif src == 1:
                done = self.pio.gpio._s((self.in_base + idx) % 32) == pol
            elif src == 2:
                f = idx & 7
                done = self.pio.irq[f] == pol
                if done and pol:
                    self.pio.irq_clr.add(f)
            else:
                done = self.pio.gpio._s(self.jmp_pin) == pol
        elif op == 2:                                       # IN
            if self.autopush and self.isr_cnt >= self.push_thresh and not self._push(True):
                done = False
            else:
                n = b or 32
                v = {0: lambda: self._pins_in(n), 1: lambda: self.x, 2: lambda: self.y, 3: lambda: 0,
                     6: lambda: self.isr, 7: lambda: self.osr}[a]()
                self._in_bits(v, n)
                if self.autopush and self.isr_cnt >= self.push_thresh:
                    if len(self.rxf) < self.rx_depth:
                        self._push(True)
        elif op == 3:                                       # OUT
            if self.autopull and self.osr_cnt >= self.pull_thresh:
                if not self._pull(True):
                    done = False
            if done:
                v = self._out_bits(b)
                if a == 0:
                    self._write_pins(self.out_base, self.out_count, v)
                elif a == 1:
                    self.x = v
                elif a == 2:
                    self.y = v
                elif a == 5:
                    nxt = v & 0x1F
                elif a == 6:
                    self.isr, self.isr_cnt = v, b or 32
                elif a != 3:
                    raise NotImplementedError(f"OUT dest {a}")
        elif op == 4:                                       # PUSH / PULL
            if_bit, blk = (ins >> 6) & 1, (ins >> 5) & 1
            if (ins >> 7) & 1 == 0:
                if if_bit and self.isr_cnt < self.push_thresh:
                    pass
                else:
                    done = self._push(blk)
            else:
                if if_bit and self.osr_cnt < self.pull_thresh:
                    pass
                else:
                    done = self._pull(blk)
        elif op == 5:                                       # MOV
            dst, mop, src = a, (ins >> 3) & 3, ins & 7
            v = {0: lambda: self._pins_in(32), 1: lambda: self.x, 2: lambda: self.y, 3: lambda: 0,
                 6: lambda: self.isr, 7: lambda: self.osr}[src]()
            if mop == 1:
                v = (~v) & MASK32
            elif mop == 2:
                v = int(f"{v:032b}"[::-1], 2)
            if dst == 1:
                self.x = v
            elif dst == 2:
                self.y = v
            elif dst == 6:
                self.isr, self.isr_cnt = v, 0
            elif dst == 7:
                self.osr, self.osr_cnt = v, 0
            elif dst == 0:
                self._write_pins(self.out_base, self.out_count, v)
            elif dst == 5:
                nxt = v & 0x1F
            else:
                raise NotImplementedError(f"MOV dest {dst}")
        elif op == 6:                                       # IRQ
            clr, wait, idx = (ins >> 6) & 1, (ins >> 5) & 1, ins & 7
            if wait:
                raise NotImplementedError("irq wait")
            if clr:
                self.pio.irq_clr.add(idx)
            else:
                self.pio.irq_set.add(idx)
        else:                                               # SET
            if a == 0:
                self._write_pins(self.set_base, self.set_count, b)
            elif a == 1:
                self.x = b
            elif a == 2:
                self.y = b
            else:
                raise NotImplementedError(f"SET dest {a}")
        if not done:
            self.stalled_cycles += 1
            return
        self.delay = dly
        if nxt is not None:
            self.pc = nxt
        else:
            self._advance()


class PIO:
    def __init__(self, gpio):
        self.gpio = gpio
        self.imem = [0] * 32
        self.irq = [0] * 8
        self.irq_set, self.irq_clr = set(), set()
        self.sms = []

    def add_sm(self, prog, offset):
        sm = SM(self, len(self.sms), prog, offset)
        self.sms.append(sm)
        return sm

    def step(self):
        for sm in self.sms:
            sm.step()

    def commit(self):
        for f in self.irq_clr:
            self.irq[f] = 0
        for f in self.irq_set:
            self.irq[f] = 1
        self.irq_set.clear()
        self.irq_clr.clear()
