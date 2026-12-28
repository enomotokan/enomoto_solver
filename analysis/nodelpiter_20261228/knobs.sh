#!/bin/bash
# 片方の条件だけ変える実験 (hp = HiGHS のサブ MIP の前処理の後、元の並び・q1・q2)。前処理なし・同じ打ち切り値・200 ノード・1T・直列
# bash knobs.sh <当方の版の木> <hd2n> <置き場>
cd "$(dirname "$0")"; W=$1; H=$2; O=$3; ME=$(git rev-parse --git-dir)/measuring; printf "pid %s\nwhat nodelpiter knobs\n" $$ > $ME; mkdir -p logs_k
ours() { p=$1; f=$2; c=$3; t=$4; shift 4; o=logs_k/${p}_${f}_ours_$t.log
  [ -s $o.gz ] || { env PYTHONPATH=$W/python OPENBLAS_NUM_THREADS=1 ENOMOTO_MIP_LOG=1 ENOMOTO_T_MIP_SEED=1 ENOMOTO_MIP_NO_PRESOLVE=1 ENOMOTO_MIP_CUTOFF=$c ENOMOTO_MIP_NODE_LIMIT=200 ENOMOTO_MIP_NODELP_DIAG=1 "$@" \
     timeout 260 python3 $W/scripts/run_miplib_benchmark.py --worker-ours $O/$p/$f.mps --time-limit 200 --threads 1 > $o 2>&1; gzip $o; }; }
hi() { p=$1; f=$2; c=$3; t=$4; shift 4; o=logs_k/${p}_${f}_highs_$t.log
  [ -s $o.gz ] || { env HIGHS_NODELP=1 "$@" timeout 260 $H $O/$p/$f.mps presolve=off time_limit=200 mip_max_nodes=200 mip_rel_gap=0 objective_bound=$c mip_heuristic_effort=0 > $o 2>&1; gzip $o; }; }
for f in hp hp_q1 hp_q2; do for pc in map14860-20:-839.0000008 map18:-641.0000006; do p=${pc%%:*}; c=${pc##*:}
  hi $p $f $c def A=1
  ours $p $f $c off ENOMOTO_MIP_NODELP_BFRT_GROUP=off
  ours $p $f $c gz ENOMOTO_MIP_NODELP_BFRT_GROUP=h
  ours $p $f $c gzpert ENOMOTO_MIP_NODELP_BFRT_GROUP=1
  ours $p $f $c nopert ENOMOTO_MIP_NODELP_BFRT_GROUP=off ENOMOTO_MIP_NODELP_PERTURB=0
  ours $p $f $c gzexact ENOMOTO_MIP_NODELP_BFRT_GROUP=h ENOMOTO_MIP_NODELP2=X
  hi $p $f $c nopert HIGHS_LPOPT=dual_simplex_cost_perturbation_multiplier=0
  hi $p $f $c noflip HIGHS_NOFLIP=1
  hi $p $f $c devex HIGHS_LPOPT=simplex_dual_edge_weight_strategy=1
done; done; rm -f $ME; echo KNOBS_DONE
