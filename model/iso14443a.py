"""
iso14443a.py - bit-accurate ISO/IEC 14443-2/3 Type A + NFC Forum Type 2 helpers.

Used by:
  * model/modem_model.py   (system-level Monte-Carlo of the RX/TX timing)
  * test/test_nfc.py       (cocotb reader model driving the RTL)

All times are in carrier cycles (1/fc, fc = 13.56 MHz) unless noted.
"""
FC = 13.56e6
BIT = 128            # one bit = 128/fc  (106 kbit/s)
HALF = 64

# ---------------------------------------------------------------- CRC_A
def crc_a(data):
    """ISO/IEC 14443-3 CRC_A (poly 0x8408 reflected, init 0x6363). Returns [lo, hi]."""
    crc = 0x6363
    for b in data:
        b ^= crc & 0xFF
        b = (b ^ (b << 4)) & 0xFF
        crc = ((crc >> 8) ^ (b << 8) ^ (b << 3) ^ (b >> 4)) & 0xFFFF
    return [crc & 0xFF, crc >> 8]

def odd_parity(byte):
    return 1 ^ (bin(byte).count("1") & 1)

# ---------------------------------------------------------------- framing
def short_frame_bits(cmd7):
    """7-bit short frame (REQA 0x26 / WUPA 0x52), LSB first, no parity."""
    return [(cmd7 >> i) & 1 for i in range(7)]

def std_frame_bits(data, last_bits=8, parity=True):
    """Standard frame: each byte LSB first followed by odd parity.
    last_bits < 8 -> bit-oriented anticollision frame (final byte partial, no parity on it)."""
    bits = []
    for i, b in enumerate(data):
        n = last_bits if (i == len(data) - 1) else 8
        bits += [(b >> k) & 1 for k in range(n)]
        if parity and n == 8:
            bits.append(odd_parity(b))
    return bits

# ---------------------------------------------------------------- PCD -> PICC: modified Miller
def miller_pause_slots(bits):
    """Return list of pause start positions in half-bit slots (units of 64/fc).
    Encoding (ISO 14443-2 8.1.3.1):
      SOF            = sequence Z (pause at start of bit period)
      '1'            = sequence X (pause in middle)
      '0' after '1'  = sequence Y (no pause)
      '0' otherwise  = sequence Z
      EOF            = '0' followed by sequence Y   (logic 0 then no modulation)
    """
    slots = [0]                   # SOF = Z in bit-period 0
    prev = 0                      # SOF counts as logic '0' for the Y/Z rule
    t = 1                         # current bit index (bit-period 1 = first data bit)
    for b in bits:
        if b:
            slots.append(2 * t + 1)          # X: pause at half-bit
        elif prev == 1:
            pass                              # Y: no pause
        else:
            slots.append(2 * t)              # Z: pause at bit start
        prev = b
        t += 1
    # EOF: logic '0' then Y
    if prev == 0:
        slots.append(2 * t)
    t += 2
    return slots, t                           # t = total bit periods incl. EOF

def miller_pauses(bits, pause_len=32, start=0):
    """List of (pause_start, pause_end) in carrier cycles."""
    slots, nbit = miller_pause_slots(bits)
    return [(start + s * HALF, start + s * HALF + pause_len) for s in slots], start + nbit * BIT

def miller_decode_from_pause_ends(ends):
    """Reference decoder working purely on pause-end timestamps (what the tag sees).
    Interval between successive pause ends is 2,3 or 4 half-bits (or longer at EOF)."""
    if not ends:
        return []
    bits = []
    phase = 0          # position (in half-bits) of the last pause, mod 2 : 0 = bit start(Z), 1 = middle(X)
    last = ends[0]
    for e in ends[1:]:
        h = round((e - last) / HALF)
        last = e
        # walk h half-bit slots forward from the previous pause
        pos = phase + h
        # emit the bits fully passed: the last pause is in bit k = pos//2, at phase pos%2
        nb = pos // 2 - (0 if phase == 0 else 0)
        # bits between previous pause bit and this one
        prev_bit_index = 0
        newphase = pos % 2
        # number of bit periods advanced
        adv = pos // 2
        # bits strictly between: each is Y ('0' after '1') or contributes '0'
        # Reconstruct: previous pause bit already emitted. Intermediate bits:
        for _ in range(adv - 1):
            bits.append(0)
        bits.append(1 if newphase == 1 else 0)
        phase = newphase
    return bits

# ---------------------------------------------------------------- PICC -> PCD: Manchester on fc/16 subcarrier
def manchester_tx_bits(data_bits):
    """Tag response: SOF ('1') + data bits; returns list of half-bit modulation states.
    Logic 1: modulated first half, logic 0: modulated second half. EOF: no modulation."""
    hb = []
    for b in [1] + data_bits:
        hb += [1, 0] if b else [0, 1]
    return hb

def fdt_cycles(last_bit_one):
    """Frame delay time PCD->PICC (n=9): from end of last pause to first modulation edge."""
    return 9 * BIT + (84 if last_bit_one else 20)

# ---------------------------------------------------------------- Type 2 tag memory image
def default_memory(uid7, rw_pages=12):
    """64-byte NFC Forum Type 2 static memory (16 pages x 4 bytes), NDEF URI record."""
    cl1 = [0x88] + uid7[0:3]
    bcc0 = cl1[0] ^ cl1[1] ^ cl1[2] ^ cl1[3]
    bcc1 = uid7[3] ^ uid7[4] ^ uid7[5] ^ uid7[6]
    mem = [0] * 64
    mem[0:4] = uid7[0:3] + [bcc0]
    mem[4:8] = uid7[3:7]
    rom_lock = ~((1 << (4 + rw_pages)) - 1) & 0xFFFF   # static locks for ROM pages
    mem[8:12] = [bcc1, 0x48, rom_lock & 0xF8, rom_lock >> 8]      # internal, lock0, lock1
    mem[12:16] = [0xE1, 0x10, 0x06, 0x00]     # CC: NDEF v1.0, 48 bytes, R/W
    url = b"tinytapeout.com"
    ndef = [0xD1, 0x01, len(url) + 1, 0x55, 0x04] + list(url)   # URI, https://
    tlv = [0x03, len(ndef)] + ndef + [0xFE]
    mem[16:16 + len(tlv)] = tlv
    return mem
