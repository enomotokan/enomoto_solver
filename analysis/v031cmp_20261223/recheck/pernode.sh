#!/bin/bash
# mas76・eil33-2 の 1 ノードあたりの手間の比べ (HEAD5 の依頼 2026-12-23、Gkoa)。0.3.1 (作業木 ../es_gk、c515cc5d5a) と先端 (この作業木) を
# 1T・種 1・600 秒、ENOMOTO_MIP_LOG=1 で回し、ログを pernode_logs/<問題>_<腕>.log に残す。腕は v031・tip と、引数で足す K=V の腕 (名前=K=V,...)。
# リポジトリの根から: bash analysis/v031cmp_20261223/recheck/pernode.sh 問題... [-- 腕名=K=V,K=V ...]
set -u
cd "$(dirname "$0")/../../.."
for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done
export OPENBLAS_NUM_THREADS=1
D=analysis/v031cmp_20261223/recheck; L=$D/pernode_logs; mkdir -p $L
probs=(); arms=()
while [ $# -gt 0 ]; do [ "$1" = "--" ] && { shift; arms=("$@"); break; }; probs+=("$1"); shift; done
V031=/home/user/es_gk
run() { # 問題 腕名 作業木 [K=V ...]
  local p=$1 a=$2 wt=$3; shift 3
  [ -s $L/${p}_$a.log ] && return
  env "$@" PYTHONPATH=$wt/python ENOMOTO_MIP_THREADS=1 ENOMOTO_T_MIP_SEED=1 ENOMOTO_MIP_LOG=1 timeout 1300 python3 $wt/scripts/run_miplib_benchmark.py --worker-ours $PWD/.miplib_cache/$p.mps --time-limit 600 --threads 1 > $L/${p}_$a.log 2>&1
  echo "$p $a $(grep '^{' $L/${p}_$a.log | cut -c1-140)"
}
for p in "${probs[@]}"; do
  if [ ${#arms[@]} -eq 0 ]; then
    run $p v031 $V031
    run $p tip $PWD
  fi
  for spec in "${arms[@]}"; do
    name=${spec%%=*}; kv=${spec#*=}
    run $p $name $PWD $(echo $kv | tr ',' ' ')
  done
done
