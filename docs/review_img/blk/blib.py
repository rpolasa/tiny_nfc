import schemdraw, schemdraw.elements as elm, schemdraw.logic as logic
schemdraw.config(fontsize=10, lw=1.2)
NET = "#b45309"; INST = "#1d4ed8"; GREY = "#555"
def L(d, p, t, ha="center", va="center", c="#000", fs=9, w=None):
    d.add(elm.Label().at(p).label(t, fontsize=fs, halign=ha, valign=va, color=c))
def W(d, *pts):
    for a, b in zip(pts, pts[1:]): d.add(elm.Line().at(a).to(b))
def D(d, p): d.add(elm.Dot().at(p))
def net(d, p, t, ha="left"):  # net label at a wire end
    L(d, (p[0] + (0.15 if ha == "left" else -0.15), p[1]), t, ha=ha, c=NET)
def pad(d, p, t, ha="right"):
    d.add(elm.Dot(open=True).at(p)); L(d, (p[0] + (-0.25 if ha == "right" else 0.25), p[1]), t, ha=ha, c="#000", fs=10)
def mux(d, xy, ins, out, sel, title=None, h=None):
    pins = [elm.IcPin(name=n, side="left", lblsize=8, anchorname=n) for n in ins[::-1]] + [elm.IcPin(name=out, side="right", lblsize=8, anchorname=out), elm.IcPin(name=sel, side="bot", lblsize=8, anchorname=sel)]
    m = d.add(elm.Multiplexer(pins=pins, edgepadH=-0.3, pinspacing=0.8, pinfontsize=8).theta(0).at(xy).anchor("center"))
    if title: L(d, (m.center[0], m.center[1] + 0.6 * len(ins) + 0.5), title, c=INST, fs=8.5)
    return m
def box(d, x, y, w, h, title, lines=(), fc="#f4f4f2"):
    d.add(elm.Ic(pins=[], size=(w, h)).theta(0).at((x, y)).anchor("center").fill(fc))
    L(d, (x, y + h / 2 - 0.35), title, c=INST, fs=9.5)
    for i, s in enumerate(lines): L(d, (x, y + h / 2 - 0.85 - 0.42 * i), s, c=GREY, fs=8)
def buf(d, a, title, sub=None, inv=False):
    e = d.add((logic.Not() if inv else logic.Buf()).theta(0).at(a))
    L(d, (e.center[0], e.center[1] + 0.75), title, c=INST, fs=8.5)
    if sub: L(d, (e.center[0], e.center[1] - 0.75), sub, c=GREY, fs=8)
    return e

def gnd(d, p): d.add(elm.Ground().theta(0).at(p))
def vdd(d, p): d.add(elm.Vdd().theta(0).at(p))
def isrc_down(d, top, length, label=None, side="right"):
    """current source from top node down to ground (sink)"""
    d.add(elm.SourceI().at(top).down().length(length))
    gnd(d, (top[0], top[1] - length))
    if label: L(d, (top[0] + (0.35 if side == "right" else -0.35), top[1] - length / 2), label, ha="left" if side == "right" else "right", c=INST, fs=8.5)
def cap_down(d, top, length, label=None, side="left"):
    d.add(elm.Capacitor(scale=0.6).at(top).to((top[0], top[1] - length)))
    gnd(d, (top[0], top[1] - length))
    if label: L(d, (top[0] + (0.35 if side == "right" else -0.35), top[1] - length / 2), label, ha="left" if side == "right" else "right", c=INST, fs=8.5)
