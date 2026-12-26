#!/bin/bash
# 束の印を入れて fuzz 一式を回す (domcutfix_20261223/domfuzz.sh の写し): bash fuzz_pre.sh <スレッド数> <並べる数> <印の値 | off> <名札>
# off は印を付けない (その版の既定のまま。LP の b1 は既定で入る)。環境変数 ENOMOTO_* は全部外してから回す。ログは logs_fuzz/<名札>_t<スレッド数>/ (コミットしない)。時間は比べないので並べて回す。
set -u
D="$(cd "$(dirname "$0")" && pwd)"; cd "$D/../.."; export PYTHONPATH="$PWD/python" OPENBLAS_NUM_THREADS=1
for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done
export ENOMOTO_MIP_THREADS=$1; NP=$2; [ "$3" = off ] || export ENOMOTO_MIP_NOCONST=$3
for kv in ${XENV:-}; do export "$kv"; done  # ほかの印 (空白区切りの 名=値)
L=$D/logs_fuzz/$4_t$1; mkdir -p $L
run() { while [ "$(jobs -rp | wc -l)" -ge "$NP" ]; do wait -n; done; run1 "$@" & }
run1() {
  name=$1; shift
  env ENOMOTO_MIP_REL_GAP=1e-9 timeout 3000 python3 "$@" > $L/$name.log 2>&1; rc=$?
  echo "$name | $* | rc=$rc | $(grep -iE "bad|mismatch|wrong" $L/$name.log | tail -1 | cut -c1-200) | $(tail -1 $L/$name.log | cut -c1-160)"
}
run tiny benchmarks/equiv2_bug_20261022/fuzz_tiny.py 400 0
run highs scripts/mip_fuzz_vs_highs.py 300 0
run objint analysis/objint_20261112/fuzz_objint.py 1000 0
run slack analysis/wrongans_20261112/seed14/fuzz_slack.py 1000 0
run rcbig analysis/prelcg_20261206/fuzz_rcbig.py 1000 0 big
run bigbound scripts/mip_fuzz_bigbound.py 1000 0
run bigm scripts/mip_fuzz_bigm.py 300 0
run clique scripts/mip_fuzz_clique.py 500 0
run fixed_charge scripts/mip_fuzz_fixed_charge.py 500 0
run genlazy scripts/mip_fuzz_genlazy.py 500 0
run implint scripts/mip_fuzz_implint.py 300 0
run objclq scripts/mip_fuzz_objclq.py 300 0
run components scripts/mip_fuzz_components.py 200 0
run mcf scripts/mip_fuzz_mcf.py 200 0
run symmetric scripts/mip_fuzz_symmetric.py 400 0
run sym_infeas scripts/mip_fuzz_sym_infeas.py 500 0
run binpack scripts/mip_fuzz_binpack.py 300 0
run symeq scripts/mip_fuzz_symeq.py 600 0
FUZZ_TL=20 run symeq2 scripts/mip_fuzz_symeq.py 200 0 2
run lp_simplex scripts/lp_fuzz_vs_highs.py 1000 simplex
run lp_ipm scripts/lp_fuzz_vs_highs.py 500 interior
run lp_wide scripts/lp_fuzz_wide.py 1000 0
run lp_wide_mip scripts/lp_fuzz_wide.py 500 0 mip
wait; echo DONE
