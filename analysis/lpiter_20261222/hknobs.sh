#!/bin/bash
# 書き出した根の LP を HiGHS で、設定を 1 つずつ変えて解く (analysis/rootlp_iter_20261211/hlp.py)。使い方: bash hknobs.sh <LP の MPS> <秒>
M=$1; T=$2
export OPENBLAS_NUM_THREADS=1
for o in "" dual_simplex_cost_perturbation_multiplier=0 simplex_dual_edge_weight_strategy=1 simplex_dual_edge_weight_strategy=0 simplex_scale_strategy=0 simplex_crash_strategy=1 simplex_strategy=4 random_seed=1 random_seed=2 random_seed=3 presolve=on; do
  echo "$(basename $M .mps) ${o:-既定} $(python3 -I $(dirname $0)/../rootlp_iter_20261211/hlp.py $M $T $o | tail -1)"
done
