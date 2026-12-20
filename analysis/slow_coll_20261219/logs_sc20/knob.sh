#!/bin/bash
S=/tmp/claude-0/s/523365625606/scratchpad/hs
M=/home/user/es_coll/.miplib_cache/supportcase20.mps
export OPENBLAS_NUM_THREADS=1
cd $S; mkdir -p kn
run(){ n=$1; shift; SEED=1 python3 ../rw/tsrun2.py /home/user/enomoto_solver $M 1 30 $S/kn/$n.log "$@" >/dev/null; echo "$n $(grep -m1 'cut loop done' kn/$n.log | sed 's/.*cut loop done: //' | cut -c1-140) | $(grep -m1 'cut round 0:.*cuts (of' kn/$n.log | grep -o '[0-9]* cuts (of [0-9]*')"; }
run base
run maxpar09 ENOMOTO_T_CUTSEL_HIGHS_MAXPAR=0.9
run minrel0 ENOMOTO_T_CUTSEL_MIN_REL=0.0
run fcmr0 ENOMOTO_T_CUTSEL_FC_MIN_REL=0.0 ENOMOTO_T_CUTSEL_FC_MAXPAR=0.99
run hmax2k ENOMOTO_T_MIP_ROOT_CUT_HIGHS_MAX_CUTS=2000 ENOMOTO_T_MIP_ROOT_MAX_CUTS=2000
run hsel ENOMOTO_MIP_CUTSEL_HIGHS=1
run hsel09 ENOMOTO_MIP_CUTSEL_HIGHS=1 ENOMOTO_T_CUTSEL_HIGHS_MAXPAR=0.9 ENOMOTO_T_MIP_ROOT_CUT_HIGHS_MAX_CUTS=2000
