"""Post-process device LEFs for TritonRoute (routing on met1-met3 only):
 - drop well layers (pwell/nwell) everywhere
 - PIN geometry: keep met1..met3 only; li1 dropped, met4 moved to OBS"""
import sys, re, glob
for f in glob.glob(sys.argv[1] + "/*.lef"):
    lines = open(f).read().split("\n")
    out, obs_extra, cur, inpin = [], [], None, False
    for ln in lines:
        if re.match(r"\s*PIN ", ln): inpin = True
        if re.match(r"\s*OBS", ln): inpin = False
        m = re.match(r"\s*LAYER (\S+) ;", ln)
        if m:
            cur = m.group(1)
            if cur in ("pwell", "nwell") or (inpin and cur in ("li1", "met4")):
                continue
        elif re.match(r"\s*RECT", ln) and cur is not None:
            if cur in ("pwell", "nwell"): continue
            if inpin and cur == "li1": continue
            if inpin and cur == "met4":
                obs_extra.append(ln); continue
        else:
            cur = None if not re.match(r"\s*RECT", ln) else cur
        out.append(ln)
    if "_nf" in f:
        # multi-finger cells: pin d/s = the short met2 segment only, pin g = met1 gate bar only; rest -> OBS
        o2, pin, lay = [], None, None
        for ln in out:
            mp = re.match(r"\s*PIN (\S+)", ln)
            if mp: pin = mp.group(1)
            if re.match(r"\s*END (\S+)", ln) and pin and ln.strip() == "END " + pin: pin = None
            ml = re.match(r"\s*LAYER (\S+) ;", ln)
            if ml: lay = ml.group(1)
            mr = re.match(r"\s*RECT ([-\d.]+) ([-\d.]+) ([-\d.]+) ([-\d.]+)", ln)
            if mr and pin in ("d", "s", "g"):
                x0, y0, x1, y1 = map(float, mr.groups()); w, h = x1 - x0, y1 - y0
                if pin in ("d", "s") and lay == "met2" and w > 2 and abs(h - 0.32) < 0.02:
                    obs_extra.append(("      LAYER met2 ;", ln))
                    o2.append("        RECT %.3f %.3f %.3f %.3f ;" % (x0 + 0.61, y0, x0 + 1.21, y1)); continue
                keep = pin == "g" and lay == "met1" and h < 0.3
                if not keep:
                    obs_extra.append(("      LAYER %s ;" % lay, ln)); continue
            o2.append(ln)
        out = o2
        moved = obs_extra; obs_extra = []
        add = "".join(a + "\n" + b + "\n" for a, b in moved)
        t2 = "\n".join(out)
        t2 = t2.replace("  OBS\n", "  OBS\n" + add, 1) if "  OBS" in t2 else re.sub(r"(END \S+\nEND LIBRARY)", "  OBS\n" + add + "  END\n\\1", t2)
        out = t2.split("\n")
        cl = []
        for i, ln in enumerate(out):
            if re.match(r"\s*LAYER \S+ ;", ln) and i + 1 < len(out) and not re.match(r"\s*RECT", out[i + 1]): continue
            cl.append(ln)
        out = cl
    txt = "\n".join(out)
    if obs_extra:
        add = "      LAYER met4 ;\n" + "\n".join(obs_extra) + "\n"
        if "  OBS" in txt:
            txt = txt.replace("  OBS\n", "  OBS\n" + add, 1)
        else:
            txt = re.sub(r"(END \S+\nEND LIBRARY)", "  OBS\n" + add + "  END\n\\1", txt)
    # MIM caps: c2 (bottom plate) pin = only the far end of the bridge, outside the capm.11 keep-out;
    # the plate and the rest of the bridge become met3 obstructions (keeps vias/wires off the plate)
    m = re.search(r"(  PIN c2\n.*?LAYER met3 ;\n)((?:\s*RECT [^\n]*\n)+)", txt, re.S)
    if m:
        rects = [[float(v) for v in r.split()[1:5]] for r in re.findall(r"RECT [^;]*", m.group(2))]
        e = max(rects, key=lambda r: r[2])
        pin = [e[2] - 0.5, e[1], e[2], e[3]]
        obs = [r for r in rects if r is not e] + [[e[0], e[1], pin[0] - 0.0, e[3]]]
        txt = txt.replace(m.group(2), "        RECT %.3f %.3f %.3f %.3f ;\n" % tuple(pin))
        obs_extra3 = "      LAYER met3 ;\n" + "".join("        RECT %.3f %.3f %.3f %.3f ;\n" % tuple(r) for r in obs)
        txt = txt.replace("  OBS\n", "  OBS\n" + obs_extra3, 1)
    open(f, "w").write(txt)
