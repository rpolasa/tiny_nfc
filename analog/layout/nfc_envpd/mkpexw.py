"""Post-layout wrapper nfc_envpd_pexw with the schematic port order around magic's extracted nfc_envpd
(ext2spice orders the ports its own way).  Usage: python3 mkpexw.py nfc_envpd_pex.spice nfc_envpd_pexw.spice"""
import re, sys
SCH = "rf_in pause_env tmx ext s_env s_thr s_vz s_thl s_ecmp thr_ext th_ad th_fl th_fh VDD VSS".split()
src, dst = sys.argv[1], sys.argv[2]
txt = open(src).read().replace("\n+", " ")
m = re.search(r"^\.subckt nfc_envpd (.*)$", txt, re.M | re.I)
pex_ports = [p for p in m.group(1).split() if "=" not in p]
missing = [p for p in SCH if p not in pex_ports]
assert not missing, f"ports missing in the extracted netlist: {missing}"
o = ["* post-layout (magic C extraction) wrapper with the schematic port order",
     "* (ngspice resolves .include relative to this file)",
     f".include {src.split('/')[-1]}",
     ".subckt nfc_envpd_pexw " + " ".join(SCH),
     "X1 " + " ".join(pex_ports) + " nfc_envpd",
     ".ends"]
open(dst, "w").write("\n".join(o) + "\n")
print("pexw ports:", " ".join(pex_ports))
