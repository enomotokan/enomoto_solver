#!/bin/bash
# valgrind で 1 問を解く: prof.sh <tool: dhat|dhatcopy|callgrind> <問題> <スレッド数> <上限秒 (valgrind 下の壁時計)> <出力の前置き>
# 作業木 /home/user/es_prof (行情報つき・全部システム割り当て器のビルド) を使う。種 1・ENOMOTO_ の環境変数はすべて外す。
set -e
TOOL=$1; P=$2; TH=$3; TL=$4; OUT=$5
WT=/home/user/es_prof
MPS=$(cd $WT && python -c "import sys; sys.path.insert(0,'scripts'); import run_miplib_benchmark as rb; from pathlib import Path; print(rb.fetch('$P', Path('.miplib_cache')))")
case $TOOL in
  dhat) V="--tool=dhat --dhat-out-file=$OUT.dhat.json" ;;
  dhatcopy) V="--tool=dhat --mode=copy --dhat-out-file=$OUT.copy.json" ;;
  callgrind) V="--tool=callgrind --callgrind-out-file=$OUT.cg --dump-instr=no" ;;
esac
cd $WT
env -u ENOMOTO_MIP_LOG $(env | grep -o '^ENOMOTO_[^=]*' | sed 's/^/-u /') ENOMOTO_MIP_THREADS=$TH ENOMOTO_T_MIP_SEED=1 OPENBLAS_NUM_THREADS=1 PYTHONPATH=$WT/python \
  valgrind $V --trace-children=no python scripts/run_miplib_benchmark.py --worker-ours "$MPS" --time-limit $TL --threads $TH 2> $OUT.vg.log | grep '^{' | tail -1
