"""Write two flat netlists of nfc_afe_ana from the LVS reference (same devices, same port order):
  nfc_afe_ana_flat.spice   ideal VDD / VSS (baseline)
  nfc_afe_ana_rsup.spice   every device's VDD / VSS terminal on its own node, joined to the macro pin by the
                           routed supply-wire resistor network of supply_r.py (scale with RSCALE=k)
Usage: python3 mk_rnet.py"""
import re, os
import supply_r as S
HERE = S.HERE
ref = open(f"{HERE}/nfc_afe_ana_lvs_ref.spice").read()
TERMS = {"nfet": ["d", "g", "s", "b"], "pfet": ["d", "g", "s", "b"], "res": ["r1", "r2", "b"], "cap": ["c1", "c2"]}
nets = {n: S.build(n) for n in ("VDD", "VSS")}
k = float(os.environ.get("RSCALE", "1"))

def kind(model):
    return "res" if "res_" in model else "cap" if "cap_" in model else "pfet" if "pfet" in model else "nfet"

def rewrite(rsup):
    out = []; extra = []
    if rsup:
        for net, (nodes, edges, pinnode, s) in nets.items():
            name = {i: f"{net}_n{i}" for i in nodes.values()}; name[s] = net
            for (inst, pn), v in pinnode.items():
                if v is not None: name[v] = f"{net}_{inst}_{pn}"
            for m, (i, j, r) in enumerate(edges):
                extra.append(f"R{net}{m} {name[i]} {name[j]} {r * k:.4g}")
            nets[net] = (nodes, edges, pinnode, s, name)
    for line in ref.splitlines():
        if line.startswith("XX") and rsup:
            tok = line.split(); inst = tok[0][1:]
            mi = next(i for i, t in enumerate(tok) if t.startswith("sky130_fd_pr__"))
            terms = TERMS[kind(tok[mi])]
            for p in range(1, mi):
                n = tok[p]
                if n in ("VDD", "VSS"):
                    pn = terms[p - 1]
                    pnode = nets[n][2].get((inst, pn))
                    if pnode is not None: tok[p] = nets[n][4][pnode]
            line = " ".join(tok)
        if line.startswith(".ends") and rsup:
            out += extra
        out.append(line)
    t = "\n".join(out) + "\n"
    t = t.replace(".subckt nfc_afe_ana ", ".subckt nfc_afe_ana_rsup " if rsup else ".subckt nfc_afe_ana_flat ")
    return t

open(f"{HERE}/nfc_afe_ana_flat.spice", "w").write("* flat (ideal supply) from the LVS reference\n" + rewrite(False))
tag = os.environ.get("TAG", "")
t = rewrite(True).replace(".subckt nfc_afe_ana_rsup ", f".subckt nfc_afe_ana_rsup{tag} ")
open(f"{HERE}/nfc_afe_ana_rsup{tag}.spice", "w").write(f"* flat + routed VDD/VSS wire R network (x{k}) from the DEF (supply_r.py)\n" + t)
print("ok")
