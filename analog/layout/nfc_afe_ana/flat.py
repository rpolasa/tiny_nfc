"""Flatten nfc_afe_ana.spice into a device list: (inst, kind, params, nets) with m expanded."""
import re, sys
def parse(path):
    subs, cur = {}, None
    for ln in open(path):
        ln = ln.strip()
        if not ln or ln.startswith("*"): continue
        t = ln.split()
        if t[0].lower() == ".subckt":
            pins = [x for x in t[2:] if "=" not in x]
            defs = dict(x.split("=") for x in t[2:] if "=" in x)
            cur = subs[t[1]] = dict(pins=pins, defs=defs, body=[])
        elif t[0].lower() == ".ends": cur = None
        elif cur is not None: cur["body"].append(t)
    return subs
def kv(toks):
    d = {}
    for x in toks:
        if "=" in x:
            k, v = x.split("=", 1); d[k.lower()] = v.strip("'")
    return d
def ev(v, env):
    v = v.strip("{}")
    return float(env.get(v, v)) if not re.match(r"^[-0-9.e]+$", v) else float(v)
def flatten(subs, top):
    out = []
    def rec(name, prefix, netmap, env):
        for t in subs[name]["body"]:
            inst = t[0]
            args = [x for x in t[1:] if "=" not in x]
            p = kv(t[1:])
            model = args[-1]; nets = [netmap.get(n, prefix + n) for n in args[:-1]]
            if model in subs:
                s = subs[model]
                e2 = {k: float(v) for k, v in s["defs"].items()}
                e2.update({k: ev(v, env) for k, v in p.items()})
                rec(model, prefix + inst + ".", dict(zip(s["pins"], nets)), e2)
                continue
            if "fet" in model:
                W, L = ev(p["w"], env), ev(p["l"], env); m = int(float(p.get("m", 1)))
                nf = int(float(p.get("nf", 1)))
                for k in range(m):
                    out.append(dict(inst=prefix + inst + (f"_{k}" if m > 1 else ""), kind="mos", model=model,
                                    W=round(W / nf, 4), L=L, NF=nf, d=nets[0], g=nets[1], s=nets[2], b=nets[3]))
            elif "res" in model:
                out.append(dict(inst=prefix + inst, kind="res", model=model, L=ev(p["l"], env),
                                r1=nets[0], r2=nets[1], b=nets[2]))
            elif "cap" in model:
                out.append(dict(inst=prefix + inst, kind="cap", model=model, W=ev(p["w"], env), L=ev(p["l"], env),
                                c1=nets[0], c2=nets[1]))
    s = subs[top]
    rec(top, "", {n: n for n in s["pins"]}, {})
    return out
if __name__ == "__main__":
    d = flatten(parse(sys.argv[1]), sys.argv[2])
    from collections import Counter
    print(len(d), Counter(x["kind"] for x in d))
    print(Counter((x["model"].split("__")[1], x.get("W"), x["L"]) for x in d))
