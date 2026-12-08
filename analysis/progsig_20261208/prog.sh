#!/bin/bash
# 前処理の LCG の進みの兆しの記録 (親の依頼 2026-12-08): 診断 ENOMOTO_MIP_PRELCG_PROG=1 を付けて A で回し、`PRELCG PROG` の行
# (再スタートごとの学んだ節の長さ・LBD・除いた空間) と回の行を logs/<問題>_t<T>_s<種>.txt に残す (コミットする)。
# リポジトリの根から: PYTHONPATH=<ビルド> KPY=<python> bash analysis/progsig_20261208/prog.sh "問題:T:種 ..."
set -u
cd "$(dirname "$0")/../.."
PY=${KPY:-python3}; D=analysis/progsig_20261208/logs; mkdir -p $D
for item in $1; do
  IFS=: read p t s <<< "$item"
  F=$D/${p}_t${t}_s$s.txt
  [ -s $F ] && continue
  OUT=$(env ENOMOTO_MIP_PRELCG=${ARM:-A} ENOMOTO_MIP_PRELCG_PROG=1 ENOMOTO_MIP_THREADS=$t ENOMOTO_T_MIP_SEED=$s ENOMOTO_MIP_LOG=1 timeout $(( ${TL:-120} + 300 )) $PY scripts/run_miplib_benchmark.py --worker-ours .miplib_cache/$p.mps --time-limit ${TL:-120} --threads $t 2> >(grep -E "PRELCG (PROG|round|summary|V:)|closed the gap" | cut -c1-600 > $F.tmp) | tail -1)
  sleep 1; { echo "RESULT $OUT"; cat $F.tmp; } > $F; rm -f $F.tmp
  echo "$item $(echo $OUT | cut -c1-100) $(grep -c 'PROG' $F)"
done
