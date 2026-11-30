import schemdraw, schemdraw.elements as elm
schemdraw.config(fontsize=10, lw=1.1)
def fet(d, kind, x, ytop, name, size, gate="L", lvt=False):
    """kind 'n' (drain on top) or 'p' (source on top). ytop = y of the top terminal. gate side L/R."""
    e = elm.NFet(bulk=False) if kind == "n" else elm.PFet(bulk=False)
    e = e.theta(0)
    if gate == "L": e = e.reverse()
    top = "drain" if kind == "n" else "source"
    e = e.anchor(top).at((x, ytop))
    el = d.add(e)
    lab_x = x + (0.25 if gate == "L" else -0.25)
    ha = "left" if gate == "L" else "right"
    d.add(elm.Label().at((lab_x + (0.0), ytop - 0.35)).label(name + (" (lvt)" if lvt else ""), fontsize=9, halign=ha, color="#1d4ed8"))
    d.add(elm.Label().at((lab_x, ytop - 1.15)).label(size, fontsize=8, halign=ha, color="#555"))
    return el
def wire(d, *pts, dot_end=False):
    for a, b in zip(pts, pts[1:]):
        d.add(elm.Line().at(a).to(b))
    if dot_end: d.add(elm.Dot().at(pts[-1]))
def dot(d, p): d.add(elm.Dot().at(p))
def lab(d, p, t, ha="center", va="center", c="#000", fs=9):
    d.add(elm.Label().at(p).label(t, fontsize=fs, halign=ha, valign=va, color=c))
def rail(d, x0, x1, y, name):
    wire(d, (x0, y), (x1, y)); lab(d, (x0 - 0.2, y), name, ha="right", fs=9)
def res(d, a, b, name, val, side="right"):
    r = d.add(elm.Resistor(scale=0.7).at(a).to(b))
    mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
    dx = 0.35 if side == "right" else -0.35
    lab(d, (mx + dx, my + 0.15), name, ha="left" if side == "right" else "right", c="#1d4ed8", fs=9)
    lab(d, (mx + dx, my - 0.3), val, ha="left" if side == "right" else "right", c="#555", fs=8)
def cap(d, a, b, name, val, side="right"):
    d.add(elm.Capacitor(scale=0.7).at(a).to(b))
    mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
    dx = 0.35 if side == "right" else -0.35
    lab(d, (mx + dx, my + 0.15), name, ha="left" if side == "right" else "right", c="#1d4ed8", fs=9)
    lab(d, (mx + dx, my - 0.3), val, ha="left" if side == "right" else "right", c="#555", fs=8)
