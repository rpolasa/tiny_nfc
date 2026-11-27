"""Final abstract LEF of nfc_afe_ana from magic's 'lef write -hide' output:
power pins USE POWER/GROUND, pin directions, drop the nwell OBS."""
import re, sys
src, dst = sys.argv[1], sys.argv[2]
t = open(src).read().replace("MACRO nfc_afe_ana_hide", "MACRO nfc_afe_ana").replace("FOREIGN nfc_afe_ana_hide", "FOREIGN nfc_afe_ana").replace("END nfc_afe_ana_hide", "END nfc_afe_ana")
dirs = {"clk_out": "OUTPUT", "pause_out": "OUTPUT", "tm_buf": "INPUT", "tm_byp": "INPUT"}
dirs.update({f"tm_s{k}": "INPUT" for k in range(1, 8)})
def fix(m):
    name, body = m.group(1), m.group(2)
    if name == "VDD": body = body.replace("USE SIGNAL", "USE POWER")
    if name == "VSS": body = body.replace("USE SIGNAL", "USE GROUND")
    if name in dirs: body = body.replace("DIRECTION INOUT", "DIRECTION " + dirs[name])
    return f"  PIN {name}\n{body}  END {name}\n"
t = re.sub(r"  PIN (\S+)\n(.*?)  END \1\n", fix, t, flags=re.S)
t = re.sub(r"      LAYER nwell ;\n(        RECT [^\n]*\n)+", "", t)
t = re.sub(r"      LAYER pwell ;\n(        RECT [^\n]*\n)+", "", t)
# met3: obstruct the whole macro between the power straps -- the MIM caps need 2.68 um (capm.11) /
# 1.2 um (capm.2b_a) to any unrelated met3, which the geometry bbox from 'lef write -hide' does not cover
sx, sy = map(float, re.search(r"SIZE\s+(\S+)\s+BY\s+(\S+)", t).groups())
i = t.index("  OBS\n")
t = t[:i] + re.sub(r"(      LAYER met3 ;\n)(        RECT [^\n]*\n)+", "\\1        RECT 0.000 3.300 %.3f %.3f ;\n" % (sx, sy - 3.3), t[i:], count=1)
open(dst, "w").write(t)
