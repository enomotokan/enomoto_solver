#!/bin/bash
# 公開の候補の最後の突き合わせ: final.sh <版> <list|cong|full|again> [種の初め (既定 100000)]。線は README の「確かめの線を改める」と「線に足す」。秒は測らないので並列 (計測中は走らせない)。
# list = これまでに誤った種 (既定と CONGFIX=0、1T・4T)。cong = CONGFIX=0 で新しい 2 万種 (1T)。full = 既定で新しい 1T 10 万種・4T 2 万種。again = 既定と CONGFIX=0 で 1T 2 万種・4T 5 千種と、狙った型 i の 1T 5 千・4T 千 (後から直しを足した時の確かめ直し)。比べる相手は A と HiGHS の 1T
v=$1; D=$(cd "$(dirname "$0")" && pwd); B=${3:-100000} O=/home/user/rel040/final_$v; mkdir -p $O; export OPENBLAS_NUM_THREADS=1 D O; cd /
if [ $2 = list ]; then python3 $D/known.py $v; exit; fi
one() { f=$O/$1_$2_$3_$4.jsonl; [ -s $f ] || timeout 3000 python3 $D/xf.py $1 $2 $3 250 $4 $f > $O/$1_$2_$3_$4.log 2>&1 || echo "失敗 $*"; }; export -f one
j() { V=$1 T=$2; shift 2; while [ $# -gt 0 ]; do for s in $(seq $B 250 $((B - 1 + $2))); do echo $V $1 $s $T; done; shift 2; done; }
# cong の種は full の初めと重なる (同じ種を既定と CONGFIX=0 の両方で解く)
c="n 10000 c 3000 w 2000 m 2000 e 3000"; f="n 60000 e 10000 c 10000 w 10000 m 10000"; t="n 12000 e 2000 c 2000 w 2000 m 2000"
case $2 in cong) { j ${v}C 1 $c; j A 1 $c; j H 1 $c; } ;; full) { j $v 1 $f; j $v 4 $t; j A 1 $f; j H 1 $f; } ;; again) { j $v 1 $c; j ${v}C 1 $c; j $v 4 n 3000 e 500 c 500 w 500 m 500 i 1000; for x in $v ${v}C A H; do j $x 1 i 5000; done; j A 1 $c; j H 1 $c; } ;; esac | xargs -P 4 -L1 bash -c 'one "$@"' _
echo "済み $v $2 $(date)"; for x in ${v}C $v A; do ls $O/${x}_* > /dev/null 2>&1 && (cd $D; python3 xfexact.py $O $x x); done
