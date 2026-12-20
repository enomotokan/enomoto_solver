#!/bin/bash
# slow_coll: 1 問を 1T・種 S・上限 TL 秒で解き、結果・根のカットの終わり・木の始まり・最初と最良の暫定解の時刻を 1 行にまとめる
# (analysis/slow240e_20261219/rootcmp.sh を写し、ENOMOTO_MIP_TRACE_INC=1 の MIP-INC 行から解の時刻を足した)。
# 使い方: WT=作業木 P=問題 S=1 TL=900 bash rootcmp.sh [ENV=値 ...]  (v021 は ARM=v021、PYP で PYTHONPATH を与える)
WT=${WT:-/home/user/es_tip}; P=${P:-neos-3530905-gaula}; S=${S:-1}; TL=${TL:-900}
OUT=${OUT:-$(dirname "$(readlink -f "$0")")/logs}
mkdir -p $OUT
PY=python3; [ "$ARM" = v021 ] && PY=$WT/.v021env/bin/python
tag=$(echo "${ARM:-$(basename $WT)}${PYP:+_pyp} $*" | tr ' =/' '_-_')
log=$OUT/${P}_s${S}${TH:+_t$TH}_${tag}.err
cd $WT
r=$(env -u PYTHONPATH ${PYP:+PYTHONPATH=$PYP} "$@" ENOMOTO_MIP_LOG=1 ENOMOTO_MIP_TRACE_INC=1 ENOMOTO_MIP_THREADS=${TH:-1} ENOMOTO_T_MIP_SEED=$S OPENBLAS_NUM_THREADS=1 \
    $PY scripts/run_miplib_benchmark.py --worker-ours .miplib_cache/$P.mps --time-limit $TL --threads ${TH:-1} 2> $log | grep '^{' | tail -1)
cl=$(grep -m1 "cut loop done" $log | sed 's/.*cut loop done: //')
tr=$(grep -m1 "^TRSTAT: tree start" $log | sed 's/TRSTAT: tree start //')
inc=$(grep '^MIP-INC ' $log | awk 'NR==1{f=$2" "$3} {l=$2" "$3; n++} END{print "first", f, "last", l, "n", n}')
echo "$P s$S ${ARM:-$(basename $WT)} [$*] | $(echo "$r" | python3 -c 'import json,sys; d=json.loads(sys.stdin.read() or "{}"); print(d.get("status"), round(d.get("time") or 0,1), d.get("nodes"), d.get("objective"), d.get("root_bound"))') | inc: $inc | cut: $cl | tree: $tr"
