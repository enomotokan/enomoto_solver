#!/bin/bash
# PRBSIMPLE の確かめの特徴の調べ: 問題ごとに def (fcn) と fn を 1T・種 1・上限 TL 秒 (既定 15) で解き、
# 「PRELCG P: probing by the LCG engine」の行 (含意の締めの数・秒) と結果を out に 1 行ずつ残す。
# 使い方 (作業木の根から): TL=15 bash analysis/slow240e_20261219/featscan.sh 問題名... > feat.txt
WT=${WT:-/home/user/es_rel240e}; TL=${TL:-15}; OUT=${OUT:-/tmp/featscan}; mkdir -p $OUT
cd $WT
for P in "$@"; do
  for A in def fn; do
    E=""; [ $A = fn ] && E="ENOMOTO_MIP_PRBSIMPLE=fn"
    log=$OUT/${P}_$A.err
    r=$(env -u PYTHONPATH $E ENOMOTO_MIP_LOG=1 ENOMOTO_MIP_THREADS=1 ENOMOTO_T_MIP_SEED=1 OPENBLAS_NUM_THREADS=1 \
        timeout $((TL+120)) python3 scripts/run_miplib_benchmark.py --worker-ours .miplib_cache/$P.mps --time-limit $TL --threads 1 2> $log | grep '^{' | tail -1)
    pl=$(grep "PRELCG P: probing by the LCG engine" $log | head -3 | sed 's/.*engine: //' | tr '\n' ';')
    st=$(echo "$r" | python3 -c 'import json,sys; d=json.loads(sys.stdin.read() or "{}"); print(d.get("status"), round(d.get("time") or 0,1), d.get("root_bound"))')
    echo "$P $A | $st | $pl"
  done
done
