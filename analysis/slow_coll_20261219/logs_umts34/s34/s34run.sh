#!/bin/bash
# supportcase34 1T 200 秒: 根のサブ MIP の切り分け (済んだものは飛ばす)
cd /tmp/claude-0/s/614882342025/scratchpad/s34
W=/home/user/enomoto_solver; M=$W/.miplib_cache/supportcase34.mps
run() { n=$1; shift; [ -s v_$n.json ] && return; python3 $W/analysis/slow_coll_20261219/tsrun2.py $W $M 1 200 v_$n.err "$@" > v_$n.json.part && mv v_$n.json.part v_$n.json; echo "$n $(cut -c1-120 v_$n.json)"; }
run def
run nosol0 ENOMOTO_T_MIP_SUBMIP_NOSOL_CAP=0
run nosol0x8 ENOMOTO_T_MIP_SUBMIP_NOSOL_CAP=0 ENOMOTO_T_MIP_SUBMIP_NODES_MULT_ROOT=8
run subcomp ENOMOTO_MIP_SUBCOMP=1
run subfj ENOMOTO_MIP_SUBFJ=1
run subcomp_nosol0 ENOMOTO_MIP_SUBCOMP=1 ENOMOTO_T_MIP_SUBMIP_NOSOL_CAP=0
run wide ENOMOTO_T_MIP_SUBMIP_NOSOL_CAP=0 ENOMOTO_T_MIP_SUBMIP_NODES_MULT_ROOT=8 ENOMOTO_T_MIP_SUBMIP_TIME_MAX=60 ENOMOTO_T_MIP_SUBMIP_TIME_FRAC=0.3
run wide_subcomp ENOMOTO_T_MIP_SUBMIP_NOSOL_CAP=0 ENOMOTO_T_MIP_SUBMIP_NODES_MULT_ROOT=8 ENOMOTO_T_MIP_SUBMIP_TIME_MAX=60 ENOMOTO_T_MIP_SUBMIP_TIME_FRAC=0.3 ENOMOTO_MIP_SUBCOMP=1
