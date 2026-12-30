#!/bin/bash
# 1T の道筋: 短い問題を 既定 と HEURSHARE=0 で解き、ノード数・解・下界を比べる (並列 3 = 数えるだけ)
cd /home/user/p20; export P20_PY=/home/user/p20/rt OPENBLAS_NUM_THREADS=1
f() { p=$1; a=$(python3 log2.py /home/user/p20/m58/$p.mps.gz 120 1 c3_$p 2>/dev/null | cut -d' ' -f2-5); b=$(ENOMOTO_MIP_HEURSHARE_RETRY=rb python3 log2.py /home/user/p20/m58/$p.mps.gz 120 1 c4_$p 2>/dev/null | cut -d' ' -f2-5); [ "$a" = "$b" ] && echo "同じ $p $a" || echo "違う $p | $a | $b"; }; export -f f
xargs -P 3 -I{} bash -c 'f {}' < short1t.txt
