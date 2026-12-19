#!/bin/bash
# 効いているカットを外した直後の反復の比べ (既定 = 双対単体法で解き直す / pd = ENOMOTO_MIP_PRIMAL_DEL=1)。1 スレッド・種 1。
# bash analysis/primal_20261129/delcmp.sh 秒 問題...  → analysis/primal_20261129/logs/<問題>_<設定>.log と delcmp.txt
cd "$(dirname "$0")/../.."
T=$1; shift
L=analysis/primal_20261129/logs; mkdir -p $L
for p in "$@"; do
  for c in def pd; do
    X="ENOMOTO_MIP_PRIMAL_DEL_LOG=1 ENOMOTO_MIP_LOG=1"; [ $c = pd ] && X="$X ENOMOTO_MIP_PRIMAL_DEL=1"
    r=$(python analysis/presize240_20261127/vlog.py $p 1 $T $X 2> $L/${p}_$c.log)
    s=$(grep PRIMAL_DEL_NEXT $L/${p}_$c.log | awk '{n++; a+=$(NF-5); b+=$(NF-1)} END{printf "%d 回 主 %d + 次 %d", n, a, b}')
    echo "$p $c | $r | $s" | tee -a analysis/primal_20261129/delcmp.txt
    gzip -f $L/${p}_$c.log
  done
done
