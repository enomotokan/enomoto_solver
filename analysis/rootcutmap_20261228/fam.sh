#!/bin/bash
# 同じ hp (前処理なし) の根の界: HiGHS は種類を 1 つずつ切る、当方は変数上下限・経路の札を 1 つずつ。bash fam.sh <当方の版> <hd3> <置き場>
cd "$(dirname "$0")"; W=$1; H=$2; O=$3; ME=$(git rev-parse --git-dir)/measuring; printf "pid %s\nwhat rootcutmap fam\n" $$ > $ME; mkdir -p logs
hi() { o=logs/$1_$2_h_$3.log; [ -s $o.gz ] || { HSEP_LOG=1 HSEP_OFF=$4 timeout 200 $H $O/$1/$2.mps presolve=off time_limit=100 mip_max_nodes=1 mip_heuristic_effort=0 > $o 2>&1; gzip $o; }
  echo "$1 $2 highs $3 $(zcat $o.gz | grep 'HSEP round' | awk 'NR==1||NR==3||NR==6{printf "%s ", $6} END{print NR" 周 "$6}')"; }
us() { p=$1; f=$2; t=$3; shift 3; o=logs/${p}_${f}_o_$t.log; [ -s $o.gz ] || { env PYTHONPATH=$W/python OPENBLAS_NUM_THREADS=1 ENOMOTO_MIP_LOG=1 ENOMOTO_MIP_DEBUG_SEPPROF=1 ENOMOTO_T_MIP_SEED=1 ENOMOTO_MIP_NO_PRESOLVE=1 ENOMOTO_MIP_NODE_LIMIT=1 "$@" timeout 200 python3 $W/scripts/run_miplib_benchmark.py --worker-ours $O/$p/$f.mps --time-limit 100 --threads 1 > $o 2>&1; gzip $o; }
  echo "$p $f ours $t $(zcat $o.gz | grep -E 'MIP: cut round [0-9]+: [0-9]+ cuts' | sed -E 's/.*obj (\S+) .*/\1/' | awk 'NR==1||NR==3||NR==6{printf "%.2f ", $1} END{printf "%d 周 %.3f", NR, $1}')"; }
for p in map18 map14860-20; do for f in hp hp_q1 hp_q2; do
  hi $p $f all ""; hi $p $f noT t; hi $p $f noP p; hi $p $f noM m; hi $p $f noI i; hi $p $f onlyP tmic; hi $p $f onlyT pmic
  us $p $f def A=1; us $p $f vbimpl ENOMOTO_MIP_VB_IMPL=1; us $p $f vbrow ENOMOTO_MIP_VB_ROWIMPL=1; us $p $f vbboth ENOMOTO_MIP_VB_IMPL=1 ENOMOTO_MIP_VB_ROWIMPL=1
  us $p $f tight ENOMOTO_MIP_PATHTIGHT=1; us $p $f mix ENOMOTO_MIP_PATHMIX=1; us $p $f all3 ENOMOTO_MIP_VB_IMPL=1 ENOMOTO_MIP_VB_ROWIMPL=1 ENOMOTO_MIP_PATHTIGHT=1 ENOMOTO_MIP_PATHMIX=1
  us $p $f hsel ENOMOTO_MIP_CUTSEL_HIGHS=1
done; done; rm -f $ME; echo FAM_DONE
