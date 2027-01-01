#!/bin/bash
# いつもの fuzz 一式 (analysis/tickscan_20261224/fuzz.sh の 16 本と、等式の多い小さな LP・MIP の eqtri、2 スレッド以上なら同じ種のくり返し)。結果の行に rc=0 でないものがあれば見る。
# bash scripts/fuzz_all.sh <スレッド数> <NAME=値[,NAME=値]> <腕の名> <python/ の置き場> <ログの置き場> [同時に回す本数 4]
set -u
T=$1 V=$2; export PYTHONPATH=$4; L=$5/t${T}_$3; J=${6:-4}; mkdir -p $L; cd "$(dirname "$0")/.."
for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done
export ENOMOTO_MIP_THREADS=$T ${V//,/ } ENOMOTO_MIP_REL_GAP=1e-9 OPENBLAS_NUM_THREADS=1 L
one() {
  n=$1; shift; python3 "$@" > $L/$n.log 2> $L/$n.err; rc=$?
  echo "$n rc=$rc panic $(grep -c panicked $L/$n.err) | $(tail -1 $L/$n.log)"
  tail -c 200000 $L/$n.err > $L/$n.err.t; mv $L/$n.err.t $L/$n.err
}
export -f one
P=benchmarks/equiv2_bug_20261022/fuzz_tiny.py; O=analysis/objint_20261112/fuzz_objint.py; S=analysis/wrongans_20261112/seed14/fuzz_slack.py
# 4T のくり返し (scripts/mip_fuzz_repeat.py)。1 スレッドはほぼ決定的なので回さない
[ $T -gt 1 ] && for g in 0 1 2 3; do echo fuzz_repeat$g scripts/mip_fuzz_repeat.py $g; done | xargs -P 4 -L 1 bash -c 'one "$@"' _
xargs -P $J -L 1 bash -c 'one "$@"' _ <<X
fuzz_tiny $P 400 0
fuzz_highs scripts/mip_fuzz_vs_highs.py 300 0
fuzz_objint $O 1000 0
fuzz_slack $S 1000 0
fuzz_tiny2 $P 400 1000
fuzz_objint2 $O 1000 5000
fuzz_slack2 $S 1000 5000
fuzz_bigbound scripts/mip_fuzz_bigbound.py 1000 0
fuzz_rcbig analysis/prelcg_20261206/fuzz_rcbig.py 1000 0 big
fuzz_clique scripts/mip_fuzz_clique.py 500 0
fuzz_fixed_charge scripts/mip_fuzz_fixed_charge.py 500 0
fuzz_genlazy scripts/mip_fuzz_genlazy.py 500 0
fuzz_symmetric scripts/mip_fuzz_symmetric.py 200 0
fuzz_components scripts/mip_fuzz_components.py 200 0
fuzz_mcf scripts/mip_fuzz_mcf.py 200 0
fuzz_vallink scripts/mip_fuzz_vallink.py 1000 0
fuzz_mtz scripts/mip_fuzz_mtz.py 1000 0
fuzz_cong scripts/mip_fuzz_cong.py 2000 0
fuzz_smallcoef analysis/highsfix_20261211/fuzz_smallcoef.py 2000 0 5
fuzz_eqtri scripts/mip_fuzz_eqtri.py 4000 0 --threads $T
fuzz_eqtri_skip scripts/mip_fuzz_eqtri.py 4000 100000 --skip each --threads $T
X
