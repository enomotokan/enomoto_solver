#!/bin/bash
# 同じサブ MIP (o_0 = 当方の前処理の後、hp = HiGHS のサブ MIP の前処理の後) を、前処理なし・同じ打ち切り値・200 ノードで両方に解かせる。1T・直列
# bash same.sh <当方の版の木> <hd2> <置き場>
cd "$(dirname "$0")"; W=$1; H=$2; O=$3; ME=$(git rev-parse --git-dir)/measuring; printf "pid %s\nwhat nodelpiter same\n" $$ > $ME
ours() { p=$1; f=$2; c=$3; t=$4; shift 4; o=logs/${p}_${f}_ours_$t.log
  [ -s $o.gz ] || { env PYTHONPATH=$W/python OPENBLAS_NUM_THREADS=1 ENOMOTO_MIP_LOG=1 ENOMOTO_T_MIP_SEED=1 ENOMOTO_MIP_NO_PRESOLVE=1 ENOMOTO_MIP_CUTOFF=$c ENOMOTO_MIP_NODE_LIMIT=200 ENOMOTO_MIP_NODELP_DIAG=1 "$@" \
     timeout 260 python3 $W/scripts/run_miplib_benchmark.py --worker-ours $O/$p/$f.mps --time-limit 200 --threads 1 > $o 2>&1; gzip $o; }
  echo "== $o"; zcat $o.gz | grep -E "MIP: nodelp|^\{" | cut -c1-330; }
hi() { p=$1; f=$2; c=$3; t=$4; shift 4; o=logs/${p}_${f}_highs_$t.log
  [ -s $o.gz ] || { HIGHS_NODELP=1 timeout 260 $H $O/$p/$f.mps presolve=off time_limit=200 mip_max_nodes=200 mip_rel_gap=0 objective_bound=$c "$@" > $o 2>&1; gzip $o; }
  echo "== $o"; python3 nlp.py $o.gz; zcat $o.gz | grep HDIAG; }
for pc in map14860-20:-839.0000008 map18:-641.0000006; do p=${pc%%:*}; c=${pc##*:}
  for f in hp o_0; do
    hi $p $f $c def; hi $p $f $c noheur mip_heuristic_effort=0
    ours $p $f $c off ENOMOTO_MIP_NODELP_BFRT_GROUP=off; ours $p $f $c def ENOMOTO_MIP_NODELP_BFRT_GROUP=h; ours $p $f $c one ENOMOTO_MIP_NODELP_BFRT_GROUP=1
  done; done; rm -f $ME; echo SAME_DONE
