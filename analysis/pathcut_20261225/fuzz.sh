#!/bin/bash
# 試作 (PATHTIGHT・PATHMIX) の誤答の確かめ。analysis/cutgap_20261213/fuzz.sh の写しで、cargo test は分け、1T の台本は 3 本ずつ・4T は 1 本ずつ回す。
# リポジトリの根から: bash analysis/pathcut_20261225/fuzz.sh <1|4> <def|tt|tt2|ttmix|pk|pknc|sw|lt|cc|mb|cn>
set -u
cd "$(dirname "$0")/../.."
for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done
t=$1; ARM=$2
case $ARM in tt|ttmix) export ENOMOTO_MIP_PATHTIGHT=1;; tt2) export ENOMOTO_MIP_PATHTIGHT=2;; esac
# nearsolve_20261225 の試作: pk = PATHPICK、pknc = PATHPICK + 始点の上限なし
case $ARM in pk|pknc) export ENOMOTO_MIP_PATHPICK=1;; esac
# lt = LMSLICE_TK (wallclock_20261225 の 8 節)
[ "$ARM" = lt ] && export ENOMOTO_MIP_LMSLICE_TK=1
# cc = LCGCREEP (wallclock_20261225 の 9 節)
[ "$ARM" = cc ] && export ENOMOTO_MIP_LCGCREEP=1
# mb = LCGCREEP の m + LCGPROPBUD (同じ 9.2 節)
[ "$ARM" = mb ] && export ENOMOTO_MIP_LCGCREEP=1m ENOMOTO_MIP_LCGPROPBUD=1
# cn = LCGCREEP の n (同じ 9.2.5 節)
[ "$ARM" = cn ] && export ENOMOTO_MIP_LCGCREEP=1n
# sw = PROBE_SEPWORK
[ "$ARM" = sw ] && export ENOMOTO_MIP_PROBE_SEPWORK=1
[ "$ARM" = pknc ] && export ENOMOTO_T_MIP_PATH_STARTS=1000000000
[ "$ARM" = ttmix ] && export ENOMOTO_MIP_PATHMIX=1
export L=analysis/pathcut_20261225/fuzz_logs/$ARM; mkdir -p $L
export ENOMOTO_MIP_THREADS=$t OPENBLAS_NUM_THREADS=1 t
G=ENOMOTO_MIP_REL_GAP=1e-9
one() { n=$1; shift; env "$@" > $L/${n}_t$t.log 2>&1; rc=$?; echo "== $ARM ${n}_t$t rc=$rc: $(grep -E '^(HIGHSPY|bad|done|BAD|REFBAD|seed)' $L/${n}_t$t.log | tail -2 | tr '\n' '|')"; }
export -f one
printf '%s\n' "tiny $G python3 benchmarks/equiv2_bug_20261022/fuzz_tiny.py 400 0" "highs $G python3 scripts/mip_fuzz_vs_highs.py 300" \
 "objint python3 analysis/objint_20261112/fuzz_objint.py 1000 0" "objint2 python3 analysis/objint_20261112/fuzz_objint.py 1000 5000" \
 "slack python3 analysis/wrongans_20261112/seed14/fuzz_slack.py 1000 0" "domcol python3 analysis/pregd_20261128/fuzz_domcol.py 2000 0" \
 "eqlit python3 analysis/eqlit_20261209/fuzz_eqlit.py 300 0" "fc $G python3 scripts/mip_fuzz_fixed_charge.py 300 0" \
 "bigbound $G python3 scripts/mip_fuzz_bigbound.py 300 0" "bigm $G python3 scripts/mip_fuzz_bigm.py 300 0" \
 "sym1 $G python3 scripts/mip_fuzz_symmetric.py 200 0 1" "sym2 $G python3 scripts/mip_fuzz_symmetric.py 300 0 2" \
 "rcbig python3 analysis/prelcg_20261206/fuzz_rcbig.py 500" "symrestart python3 analysis/knowstore_20261208/fuzz_symrestart.py 200 0" \
 | xargs -P $([ $t = 1 ] && echo 3 || echo 1) -I{} bash -c 'one {}'
echo "all-done $ARM t$t"
