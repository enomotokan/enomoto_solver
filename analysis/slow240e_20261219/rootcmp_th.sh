#!/bin/bash
# slow240e: 1 問を 1T・種 S・上限 TL 秒で、環境変数を 1 つずつ足して解き、根のカットの終わりの界・木の始まり・結果を 1 行にまとめる。
# 使い方: P=pg S=1 TL=30 bash rootcmp.sh [ENV=値 ...]   (引数なしは既定。v021 は ARM=v021)
# 作業木 (WT、既定 /home/user/es_rel240e) の .miplib_cache の mps と、入っている enomoto_solver (v021 は WT/.v021env) を使う。
# PYP を与えると PYTHONPATH=$PYP でその python/ を読む (二分探索の作業木用)。
WT=${WT:-/home/user/es_rel240e}; P=${P:-pg}; S=${S:-1}; TL=${TL:-30}; OUT=${OUT:-/tmp/slow240e}
mkdir -p $OUT
PY=python3; [ "$ARM" = v021 ] && PY=$WT/.v021env/bin/python
tag=$(echo "${ARM:-cur}${PYP:+_pyp} $*" | tr ' =/' '_-_')
log=$OUT/${P}_s${S}_${tag}.err
cd $WT
r=$(python3 $(dirname "$0")/maxrss.py env -u PYTHONPATH ${PYP:+PYTHONPATH=$PYP} "$@" ENOMOTO_MIP_LOG=1 ENOMOTO_MIP_THREADS=${TH:-1} ENOMOTO_T_MIP_SEED=$S OPENBLAS_NUM_THREADS=1 \
    $PY scripts/run_miplib_benchmark.py --worker-ours .miplib_cache/$P.mps --time-limit $TL --threads ${TH:-1} 2> $log | grep '^{' | tail -1)
cl=$(grep -m1 "cut loop done" $log | sed 's/.*cut loop done: //')
tr=$(grep -m1 "^TRSTAT: tree start" $log | sed 's/TRSTAT: tree start //')
echo "$P s$S ${ARM:-cur} [$*] | $(echo "$r" | python3 -c 'import json,sys; d=json.loads(sys.stdin.read() or "{}"); print(d.get("status"), round(d.get("time") or 0,1), d.get("nodes"), d.get("root_bound"))') | cut: $cl | tree: $tr"
echo "  maxrss_mb $(( $(grep -o "MAXRSS_KB [0-9]*" $log | tail -1 | cut -d" " -f2) / 1024 ))"
