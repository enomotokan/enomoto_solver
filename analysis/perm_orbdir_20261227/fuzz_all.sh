#!/bin/bash
# 使い方: bash fuzz_all.sh <作業木 (python/ と scripts/ のある所)> <出力の置き場>。秒は見ない。2 並列
W=$1; O=$2; D=$(cd "$(dirname "$0")" && pwd); mkdir -p $O
export OPENBLAS_NUM_THREADS=1 PYTHONPATH=$W/python ENOMOTO_MIP_LOG=1
{ for k in 1000 2000 3000; do echo "python3 $D/fuzz_keep.py $W 250 $k 1 ga > $O/keep_ga_$k.txt 2>&1"; done
  echo "python3 $D/fuzz_keep.py $W 250 9000 1 g > $O/keep_g_9000.txt 2>&1"
  for t in 1 4; do for v in ga g; do
    [ $t = 1 ] && n=300 || n=150; [ $v = ga ] && b=1000 || b=5000
    for f in "symmetric $n $b 1" "symmetric $((n/3)) $((b+500)) 2" "symeq $n $b 1" "sym_infeas $((n/2)) $b" "binpack $n $b"; do set -- $f
      echo "ENOMOTO_MIP_THREADS=$t ENOMOTO_MIP_ORBDIR=$v python3 $W/scripts/mip_fuzz_$1.py $2 $3 $4 > $O/${1}_${4:-0}_${v}_t$t.log 2>&1; grep -v '^MIP\|^CUTMIX\|^HNFPRE\|^ ' $O/${1}_${4:-0}_${v}_t$t.log | tail -4 > $O/${1}_${4:-0}_${v}_t$t.txt; echo \"採った \$(grep -c 'ORBDIR: REPROBE.*: taken' $O/${1}_${4:-0}_${v}_t$t.log)\" >> $O/${1}_${4:-0}_${v}_t$t.txt; rm -f $O/${1}_${4:-0}_${v}_t$t.log"
    done; done; done; } | xargs -P 2 -d '\n' -I{} bash -c "{}"
