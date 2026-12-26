#!/bin/bash
# pathcut_20261225/fuzz.sh に入っていない 5 種類 (clique・components・genlazy・mcf・sym_infeas) の誤答の確かめ。analysis/cutgap_20261213/fuzz.sh の写しで、cargo test は分け、1T の台本は 3 本ずつ・4T は 1 本ずつ回す。
# リポジトリの根から: bash analysis/nearsolve_20261225/fuzz_extra.sh <1|4> <def|tt|tt2|ttmix|pk|pknc|sw|lt|cc>
set -u
cd "$(dirname "$0")/../.."
for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done
t=$1; export ARM=$2
case $ARM in tt|ttmix) export ENOMOTO_MIP_PATHTIGHT=1;; tt2) export ENOMOTO_MIP_PATHTIGHT=2;; esac
# nearsolve_20261225 の試作: pk = PATHPICK、pknc = PATHPICK + 始点の上限なし
case $ARM in pk|pknc) export ENOMOTO_MIP_PATHPICK=1;; esac
# lt = LMSLICE_TK (wallclock_20261225 の 8 節)
[ "$ARM" = lt ] && export ENOMOTO_MIP_LMSLICE_TK=1
# cc = LCGCREEP (wallclock_20261225 の 9 節)
[ "$ARM" = cc ] && export ENOMOTO_MIP_LCGCREEP=1
# sw = PROBE_SEPWORK
[ "$ARM" = sw ] && export ENOMOTO_MIP_PROBE_SEPWORK=1
[ "$ARM" = pknc ] && export ENOMOTO_T_MIP_PATH_STARTS=1000000000
[ "$ARM" = ttmix ] && export ENOMOTO_MIP_PATHMIX=1
export L=analysis/nearsolve_20261225/fuzz_logs/$ARM; mkdir -p $L
export ENOMOTO_MIP_THREADS=$t OPENBLAS_NUM_THREADS=1 t
G=ENOMOTO_MIP_REL_GAP=1e-9
one() { n=$1; shift; env "$@" > $L/${n}_t$t.log 2>&1; rc=$?; echo "== $ARM ${n}_t$t rc=$rc: $(grep -E '^(HIGHSPY|bad|done|BAD|REFBAD|seed)' $L/${n}_t$t.log | tail -2 | tr '\n' '|')"; }
export -f one
printf '%s\n' "clique $G python3 scripts/mip_fuzz_clique.py 500 0" "components $G python3 scripts/mip_fuzz_components.py 200 0" \
 "genlazy $G python3 scripts/mip_fuzz_genlazy.py 500 0" "mcf $G python3 scripts/mip_fuzz_mcf.py 200 0" "syminf $G python3 scripts/mip_fuzz_sym_infeas.py 200 0" \
 | xargs -P $([ $t = 1 ] && echo 3 || echo 1) -I{} bash -c 'one {}'
echo "all-done $ARM t$t"
