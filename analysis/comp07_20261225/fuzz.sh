#!/bin/bash
# fuzz の一式 (analysis/tickscan_20261224/fuzz.sh の 15 本に、実行不能・箱詰め・大きい M・同値の対称・目的のクリーク・implint を足し、数を 2 倍)。
# 小さい問題は解析の手間の上限 (20 万項) に届かず試作の道を通らないので、ENOMOTO_T_MIP_CONFLICT_WORK を小さくして回す。
# bash fuzz.sh <スレッド数> <NAME=値[,NAME=値]> <腕の名> [同時に回す本数 2]
set -u
W=${FZW:-/home/user/c7}; T=$1 V=$2; export PYTHONPATH=$W/python; L=$W/analysis/comp07_20261225/fz/t${T}_$3; J=${4:-2}; mkdir -p $L; cd $W
for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done
export ENOMOTO_MIP_THREADS=$T ${V//,/ } ENOMOTO_MIP_REL_GAP=1e-9 OPENBLAS_NUM_THREADS=1 L
one() {
  n=$1; shift; python3 "$@" > $L/$n.log 2> $L/$n.err; rc=$?
  echo "$n rc=$rc panic $(grep -c panicked $L/$n.err) | $(tail -1 $L/$n.log | cut -c1-200)"
  tail -c 100000 $L/$n.err > $L/$n.err.t; mv $L/$n.err.t $L/$n.err
}
export -f one
P=benchmarks/equiv2_bug_20261022/fuzz_tiny.py; O=analysis/objint_20261112/fuzz_objint.py; S=analysis/wrongans_20261112/seed14/fuzz_slack.py
xargs -P $J -L 1 bash -c 'one "$@"' _ <<X
sym_infeas scripts/mip_fuzz_sym_infeas.py 600 0
objint $O 2000 0
binpack scripts/mip_fuzz_binpack.py 300 0
symmetric scripts/mip_fuzz_symmetric.py 400 0
slack $S 2000 0
tiny $P 800 0
highs scripts/mip_fuzz_vs_highs.py 600 0
bigbound scripts/mip_fuzz_bigbound.py 2000 0
rcbig analysis/prelcg_20261206/fuzz_rcbig.py 2000 0 big
clique scripts/mip_fuzz_clique.py 1000 0
fixed_charge scripts/mip_fuzz_fixed_charge.py 1000 0
genlazy scripts/mip_fuzz_genlazy.py 1000 0
components scripts/mip_fuzz_components.py 400 0
mcf scripts/mip_fuzz_mcf.py 400 0
bigm scripts/mip_fuzz_bigm.py 400 0
symeq scripts/mip_fuzz_symeq.py 400 0
objclq scripts/mip_fuzz_objclq.py 400 0
implint scripts/mip_fuzz_implint.py 400 0
X
