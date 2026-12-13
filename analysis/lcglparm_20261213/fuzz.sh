#!/bin/bash
# LCGLPARM を入れた形 (ENOMOTO_MIP_LCGLPARM=1、`LCGLPARM_V=g` で値を変える) で fuzz の一式 (analysis/orbedge_20261213/fuzz_def.out と同じ 11 種 × 1T・4T) を回す:
# bash analysis/lcglparm_20261213/fuzz.sh > fuzz_lpa.out 2>&1
export ENOMOTO_MIP_LCGLPARM=${LCGLPARM_V:-1} OPENBLAS_NUM_THREADS=1
cd "$(dirname "$0")/../.."
for T in ${FUZZ_T:-1 4}; do
  for c in \
    "tiny|ENOMOTO_MIP_REL_GAP=1e-9 python3 benchmarks/equiv2_bug_20261022/fuzz_tiny.py 400 0" \
    "highs|ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_vs_highs.py 300" \
    "objint|python3 analysis/objint_20261112/fuzz_objint.py 1000 0" \
    "slack|python3 analysis/wrongans_20261112/seed14/fuzz_slack.py 1000 0" \
    "domcol|python3 analysis/pregd_20261128/fuzz_domcol.py 2000 0" \
    "eqlit|python3 analysis/eqlit_20261209/fuzz_eqlit.py 300 0" \
    "fc|ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_fixed_charge.py 300 0" \
    "bigbound|ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_bigbound.py 300 0" \
    "bigm|ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_bigm.py 300 0" \
    "sym2|ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_symmetric.py 300 0 2" \
    "symrestart|python3 analysis/knowstore_20261208/fuzz_symrestart.py 200 0"; do
    name=${c%%|*}; cmd=${c#*|}
    case " ${FUZZ_SKIP:-} " in *" $name "*) continue;; esac
    echo "== ${name}_t$T: ENOMOTO_MIP_THREADS=$T $cmd"
    env ENOMOTO_MIP_THREADS=$T bash -c "$cmd" 2>/dev/null | grep -E "^(bad|done|REFBAD|BAD|MISMATCH|HIGHSPY)" | tail -5
    echo "rc=${PIPESTATUS[0]}"
  done
done
echo all-done
