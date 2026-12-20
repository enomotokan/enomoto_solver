#!/bin/bash
# ROOTRECUT の確かめ (HEAD5 の指定の 4 問: 重くならないか・根の界の伸び・大域の固定の本数)。作業木の根から:
#   TL=600 T=1 bash analysis/rootrecut_20261220/heavy.sh > analysis/rootrecut_20261220/heavy_t1.txt
# 1 問ごとに既定 (def) と ENOMOTO_MIP_ROOTRECUT=1 (rrc) を続けて解き、結果と ROOTRECUT stats の行を 1 行ずつ出す。ログは logs/ (コミットしない)。
cd "$(dirname "$0")/../.."
D=analysis/rootrecut_20261220; mkdir -p $D/logs
TL=${TL:-600}; T=${T:-1}
for P in ${PROBS:-neos-3530905-gaula supportcase20 umts k16x240b}; do
  for A in def rrc; do
    E=""; [ $A = rrc ] && E="ENOMOTO_MIP_ROOTRECUT=1"
    log=$D/logs/${P}_${A}_t$T.err
    r=$(env -u PYTHONPATH $E ENOMOTO_MIP_LOG=1 ENOMOTO_MIP_THREADS=$T ENOMOTO_T_MIP_SEED=1 OPENBLAS_NUM_THREADS=1 \
        timeout $((TL+300)) python3 scripts/run_miplib_benchmark.py --worker-ours .miplib_cache/$P.mps --time-limit $TL --threads $T 2> $log | grep '^{' | tail -1)
    st=$(echo "$r" | python3 -c 'import json,sys; d=json.loads(sys.stdin.read() or "{}"); print(d.get("status"), round(d.get("time") or 0,1), d.get("objective"), d.get("bound"), d.get("nodes"), d.get("root_bound"))')
    rs=$(grep "MIP: ROOTRECUT stats" $log | tail -1 | sed 's/MIP: ROOTRECUT stats: //')
    echo "$P t$T $A | $st | $rs"
    gzip -f $log
  done
done
