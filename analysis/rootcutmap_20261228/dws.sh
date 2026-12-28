#!/bin/bash
# dws008-01 の根: HiGHS は種類を切る、当方は札を 1 つずつ (3 本並列、界だけ)。bash dws.sh <当方の版> <hd3> <並べ替えの置き場>
cd "$(dirname "$0")"; export W=$1 H=$2 O=$3; ME=$(git rev-parse --git-dir)/measuring; printf "pid %s\nwhat rootcutmap dws\n" $$ > $ME; mkdir -p logs_d
one() { p=dws008-01; f=$1; t=$2; m=$O/${p}_$f.mps; [ $f = q0 ] && m=../../.miplib_cache/$p.mps; o=logs_d/${f}_$t.log; [ -s $o.gz ] && return
  case $t in h-*) HSEP_LOG=1 HSEP_OFF=${t#h-} timeout 300 $H $m time_limit=120 mip_max_nodes=1 > $o 2>&1;;
  *) case $t in tight) v="ENOMOTO_MIP_PATHTIGHT=1";; mix) v="ENOMOTO_MIP_PATHMIX=1";; slack0) v="ENOMOTO_MIP_PATHH_SLACK=0";; vbrow) v="ENOMOTO_MIP_VB_ROWIMPL=1";; vbboth) v="ENOMOTO_MIP_VB_ROWIMPL=1 ENOMOTO_MIP_VB_IMPL=1";; ibraw) v="ENOMOTO_MIP_IBYLD=0";; vbtight) v="ENOMOTO_MIP_VB_ROWIMPL=1 ENOMOTO_MIP_VB_IMPL=1 ENOMOTO_MIP_PATHTIGHT=1";; *) v=A=1;; esac
    env PYTHONPATH=$W/python OPENBLAS_NUM_THREADS=1 ENOMOTO_MIP_LOG=1 ENOMOTO_MIP_DEBUG_SEPPROF=1 ENOMOTO_T_MIP_SEED=1 ENOMOTO_MIP_NODE_LIMIT=1 $v timeout 300 python3 $W/scripts/run_miplib_benchmark.py --worker-ours $(realpath $m) --time-limit 120 --threads 1 > $o 2>&1;; esac; gzip $o; }
export -f one
for f in q0 q1 q2; do for t in h-x h-t h-p h-m h-i h-c def tight mix slack0 vbrow vbboth ibraw vbtight; do echo $f $t; done; done | xargs -P 3 -L 1 bash -c 'one $0 $1'
rm -f $ME; echo DWS_DONE
