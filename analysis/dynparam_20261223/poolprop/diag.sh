#!/bin/bash
# 試作 E (カットプールの伝播の止め方) の段 0: ENOMOTO_MIP_CUTPOOL_PROP_BE=d で、判定の区切りごとの手間・締めた境界・刈ったノードを読む。
# リポジトリの根から: bash analysis/dynparam_20261223/poolprop/diag.sh 秒 スレッド 問題...。ログは diag_logs/ (コミットする)
set -u
cd "$(dirname "$0")/../../.."
for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done
export PYTHONPATH=$PWD/python OPENBLAS_NUM_THREADS=1
T=$1; TH=$2; shift 2
L=analysis/dynparam_20261223/poolprop/diag_logs; mkdir -p $L
for p in "$@"; do
  f=$L/${p}_t${TH}.log
  [ -s $f.gz ] && continue
  ENOMOTO_MIP_THREADS=$TH ENOMOTO_T_MIP_SEED=1 ENOMOTO_MIP_LOG=1 ENOMOTO_MIP_CUTPOOL_PROP_BE=d timeout $((T+300)) python3 scripts/run_miplib_benchmark.py --worker-ours .miplib_cache/$p.mps --time-limit $T --threads $TH > $f 2>&1
  echo "$p $(grep '^{' $f | cut -c1-120)"; grep -E "CPBE d|cut pool propagation stopped" $f | grep -v "submip true" | head -4 | cut -c1-220
  gzip -f $f
done
