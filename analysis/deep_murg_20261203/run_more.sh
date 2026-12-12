#!/bin/bash
# timtab1 (P で唯一検出される問題) の既定・SMS=p・pqt と、murg の種 2・3 の p・pq・pqt (4T)。リポジトリの根から: bash analysis/deep_murg_20261203/run_more.sh
set -u
cd "$(dirname "$0")/../.."
L=analysis/deep_murg_20261203/logs
one() { # 問題 設定 スレッド 種 秒
  local tag=$1_$2_t$3_s$4
  env -i PATH="$PATH" HOME="$HOME" $( [ "$2" != def ] && echo ENOMOTO_MIP_SMS=$2 ) ENOMOTO_MIP_THREADS=$3 ENOMOTO_T_MIP_SEED=$4 ENOMOTO_MIP_LOG=1 \
    python scripts/run_miplib_benchmark.py --worker-ours .miplib_cache/$1.mps --time-limit $5 --threads $3 > $L/more_$tag.json 2> $L/more_$tag.log
  python -c "import json;r=json.loads(open('$L/more_$tag.json').read().splitlines()[-1]);print('$tag',r['status'],round(r['time'],1),r['objective'],round(r['bound'],2),r['nodes'])"
}
for th in 1 4; do for v in def p pqt; do one timtab1 $v $th 1 120; done; done
for s in 2 3; do for v in def p pq pqt; do one neos-3046615-murg $v 4 $s 300; done; done
