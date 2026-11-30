#!/bin/bash
# tiny_nfc v7 - one-shot build + signoff with hard pass/fail gates, for the iic-osic-tools container
# (hpretl/iic-osic-tools:2025.07, PDK_ROOT=/foss/pdks).  Run from the repository root:
#     ./run_v7.sh 2>&1 | tee run_v7.log
# Every gate prints "GATE <name> PASS|FAIL ..." and the script stops at the first FAIL.
# Submit v7 only if the last line is "ALL GATES PASS"; otherwise submit the signed-off v6 tile.
# SKIP_HARDEN=1 re-checks an existing LibreLane run (flow/runs/$RUN) instead of hardening again.
# REUSE_RTL_CORE=1 keeps a passing logs_rtl_core.txt instead of re-running the 30-40 min core suite.
set -u
export PDK_ROOT=${PDK_ROOT:-/foss/pdks} PDK=sky130A
ROOT="$(cd "$(dirname "$0")" && pwd)"; cd "$ROOT"
RUN=${RUN:-v7}
fail() { echo "GATE $1 FAIL $2"; echo "STOPPED AT GATE $1 - submit v6"; exit 1; }
pass() { echo "GATE $1 PASS $2"; }

# ---- 0. v4 AFE macro must be byte-identical to the signed-off v6 views
for f in nfc_afe_ana.gds nfc_afe_ana.lef; do
  m=$(md5sum analog/layout/nfc_afe_ana/$f | cut -d' ' -f1)
  grep -q "$m  $f" analog/layout/nfc_afe_ana/v4_md5.txt || fail v4_views "$f md5 $m differs from v4_md5.txt"
done
pass v4_views "nfc_afe_ana GDS/LEF identical to v6"

# ---- 1. RTL regression (core + top level). Each suite has its own SIM_BUILD: with a shared one, make sees an
#         up-to-date sim.vvp from the previous suite and does not recompile for the new toplevel
# REUSE_RTL_CORE=1: keep a passing logs_rtl_core.txt from an earlier run instead of re-running the core suite
if [ "${REUSE_RTL_CORE:-0}" = "1" ] && grep -q "TESTS=7 PASS=7 FAIL=0" logs_rtl_core.txt 2>/dev/null; then
  echo "  REUSE_RTL_CORE=1: using the existing logs_rtl_core.txt"
else
  make -C test SIM=icarus SIM_BUILD=sim_build_core > logs_rtl_core.txt 2>&1
fi
grep -q "FAIL=0" logs_rtl_core.txt && grep -q "TESTS=7 PASS=7" logs_rtl_core.txt || fail rtl_core "see logs_rtl_core.txt"
pass rtl_core "$(grep -o 'TESTS=[0-9]* PASS=[0-9]* FAIL=[0-9]*' logs_rtl_core.txt | tail -1)"
rm -rf test/sim_build_top; make -C test SIM=icarus TOP=yes SIM_BUILD=sim_build_top > logs_rtl_top.txt 2>&1
grep -q "TESTS=9 PASS=9 FAIL=0" logs_rtl_top.txt || fail rtl_top "see logs_rtl_top.txt"
pass rtl_top "$(grep -o 'TESTS=[0-9]* PASS=[0-9]* FAIL=[0-9]*' logs_rtl_top.txt | tail -1)"

# ---- 2. envelope-detector macro: by default the delivered views (built and signed off on 30 Nov: route 0,
#         magic DRC 0, LVS unique) are re-verified with this container's magic / netgen; REBUILD_ENVPD=1
#         regenerates them from the schematic first
if [ "${REBUILD_ENVPD:-0}" = "1" ]; then
  ( cd analog/layout/nfc_envpd && bash ./build.sh ) > logs_envpd.txt 2>&1
  V=$(grep -E "Number of violations" analog/layout/nfc_envpd/work/out/route.log | tail -1 | awk '{print $NF}')
  [ "${V:-x}" = "0" ] || fail envpd_route "detailed-route violations: ${V:-none reported}"
  pass envpd_route "0 violations"
fi
( cd analog/layout/nfc_envpd && bash ./verify.sh ) > logs_envpd_verify.txt 2>&1
grep -q "DRCCOUNT 0" logs_envpd_verify.txt || fail envpd_drc "see analog/layout/nfc_envpd/verify/drc.txt"
pass envpd_drc "magic DRC 0 on nfc_envpd.gds"
grep -q "Circuits match uniquely" analog/layout/nfc_envpd/verify/nfc_envpd.lvs.out || fail envpd_lvs "see analog/layout/nfc_envpd/verify/nfc_envpd.lvs.out"
grep -q "Property errors" analog/layout/nfc_envpd/verify/nfc_envpd.lvs.out && fail envpd_lvs "property errors"
pass envpd_lvs "circuits match uniquely, no property errors ($(grep -o 'views .*' logs_envpd_verify.txt))"
H=$(grep -m1 SIZE analog/layout/nfc_envpd/nfc_envpd.lef | awk '{print $2, $4}')
python3 - "$H" <<'P' || fail envpd_size "LEF SIZE $H exceeds 108 x 205 um (floorplan slot x 224..332)"
import sys; w, h = map(float, sys.argv[1].split()); sys.exit(0 if w <= 108.1 and h <= 205.0 else 1)
P
pass envpd_size "LEF SIZE $H"

# ---- 4. tile: LibreLane (RW_PAGES = 2, the user minimum: no automatic reduction)
harden() {
  ( cd flow && librelane --manual-pdk --pdk-root $PDK_ROOT --run-tag $RUN --overwrite config.json ) > logs_harden_$RUN.txt 2>&1
}
check_tile() {
  M=flow/runs/$RUN/final/metrics.json
  [ -f $M ] || return 1
  python3 - $M <<'P'
import json, sys
m = json.load(open(sys.argv[1]))
g = lambda k: m.get(k)
checks = {
  "route__drc_errors": g("route__drc_errors") == 0,
  "magic__drc_error__count": g("magic__drc_error__count") == 0,
  "klayout__drc_error__count": g("klayout__drc_error__count") == 0,
  "design__lvs_error__count": g("design__lvs_error__count") == 0,
  "antenna__violating__nets": g("antenna__violating__nets") == 0,
  "timing__setup__ws": (g("timing__setup__ws") or -1) >= 0,
  "timing__hold__ws": (g("timing__hold__ws") or -1) >= 0,
  "design__max_cap_violation__count": g("design__max_cap_violation__count") == 0,
}
for k, ok in checks.items(): print(f"  {k}: {g(k)} {'ok' if ok else 'FAIL'}")
sys.exit(0 if all(checks.values()) else 1)
P
}
if [ "${SKIP_HARDEN:-0}" = "1" ]; then echo "  SKIP_HARDEN=1: re-checking the existing run $RUN"; else harden; fi
check_tile || fail tile "see flow/runs/$RUN/final/metrics.json and logs_harden_$RUN.txt"
pass tile "DRC/LVS/antenna/STA clean (run $RUN)"

# PDN stripes at the planned x (no stripe over a MIM cap): VDPWR at 5 / 60 / 112 / 131.4 / 211.4 / 239.4 um
python3 - flow/runs/$RUN/final/def/tt_um_rakesh_tiny_nfc.def <<'P' || fail pdn_stripes "stripe positions differ from the plan"
import re, sys
d = open(sys.argv[1]).read()
# vertical met4 special-net segments: "met4 <w> [+ SHAPE STRIPE] ( x y0 ) ( * y1 )" or "( x y1 )"
xs = sorted({int(m.group(1)) / 1000 for m in re.finditer(r"met4 \d+ (?:\+ SHAPE \w+ )?\( (\d+) (\d+) \) \( (?:\*|\1) (\d+) \)", d)
             if abs(int(m.group(3)) - int(m.group(2))) > 200000})
plan = [5.0, 60.0, 112.0, 131.4, 211.4, 239.4]
print("  met4 stripe centres:", xs)
ok = all(any(abs(x - (p + 0.8)) < 1.0 for x in xs) for p in plan)
sys.exit(0 if ok else 1)
P
pass pdn_stripes "stripes at the planned positions"

# ---- 5. gate level
rm -rf test/sim_build_gl; make -C test SIM=icarus GATES=yes RUN=$RUN SIM_BUILD=sim_build_gl > logs_gl.txt 2>&1
grep -q "FAIL=0" logs_gl.txt || fail gl "see logs_gl.txt"
rm -rf test/sim_build_gltop; make -C test SIM=icarus TOP=yes GATES=yes RUN=$RUN SIM_BUILD=sim_build_gltop > logs_gl_top.txt 2>&1
grep -q "FAIL=0" logs_gl_top.txt || fail gl_top "see logs_gl_top.txt"
pass gl "$(grep -o 'TESTS=[0-9]* PASS=[0-9]* FAIL=[0-9]* SKIP=[0-9]*' logs_gl.txt | tail -1) / $(grep -o 'TESTS=[0-9]* PASS=[0-9]* FAIL=[0-9]* SKIP=[0-9]*' logs_gl_top.txt | tail -1)"

# ---- 6. submission views + TT precheck
make submit RUN=$RUN > /dev/null
if [ -d "${TT_PRECHECK:-/foss/designs/tt-support-tools}" ]; then
  ( cd "${TT_PRECHECK:-/foss/designs/tt-support-tools}/precheck" && python3 precheck.py --gds "$ROOT/gds/tt_um_rakesh_tiny_nfc.gds" ) > logs_precheck.txt 2>&1 \
    || fail precheck "see logs_precheck.txt"
  ! grep -qE "^ERROR|Precheck failed" logs_precheck.txt || fail precheck "see logs_precheck.txt"
  pass precheck "TT precheck"
else
  echo "GATE precheck SKIPPED (set TT_PRECHECK=<tt-support-tools path>); run the TT precheck before submitting"
fi
# ---- 7. envelope detector post-layout (C extraction): tt + worst corners, 0.6 / 0.3 V pk. Run last so the tile
#         hardening is not held up. The 30 Nov results are in analog/ana/res3/pex.csv (an updated copy may be sent
#         after the package; drop it in and re-run with SKIP_HARDEN=1). RUN_PEX=1 re-runs the corners here (~1-2 h)
PEXCSV=analog/ana/res3/pex.csv
if [ "${RUN_PEX:-0}" = "1" ]; then
  ( cd analog/ana && ENV_FILE=../layout/nfc_envpd/nfc_envpd_pexw.spice MODEL_LIB="" MODE=ad AMPS=0.6,0.3 \
      OUT=corners_v7_pex.csv python3 corners_v7.py tt27 ss-40 ff-40 ss125 fs27 ) > logs_envpd_pex.txt 2>&1
  PEXCSV=analog/ana/corners_v7_pex.csv
fi
python3 - $PEXCSV <<'P' || fail envpd_pex "see $PEXCSV"
import csv, math, sys
rows = list(csv.DictReader(open(sys.argv[1])))
bad = [r for r in rows if r["env_false"] == "True" or r["mp_false"] == "True"
       or float(r["mp_margin_us"]) <= 0.2
       or (float(r["amp"]) >= 0.6 and not float(r["env_margin_us"]) >= 1.0)]
for r in bad: print("BAD", r)
have = {(r["corner"], r["temp"]) for r in rows if float(r["amp"]) >= 0.6}
need = {("tt", "27"), ("ss", "-40"), ("ff", "-40")}
for c in sorted(need - have): print("MISSING post-layout corner", c)
sys.exit(1 if bad or not rows or (need - have) else 0)
P
pass envpd_pex "no false pause; MPD margin > 0.2 us; envelope margin >= 1.0 us at 0.6 V pk ($PEXCSV)"

md5sum gds/tt_um_rakesh_tiny_nfc.gds lef/tt_um_rakesh_tiny_nfc.lef
echo "ALL GATES PASS"
