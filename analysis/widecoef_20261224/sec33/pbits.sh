S=/tmp/claude-0/s/690987479085/scratchpad; R=/home/user/enomoto_solver; lib=$1; n=$2; shift 2
for a in "$@"; do r=$(cd /; env PYTHONPATH=$S/$lib/python OPENBLAS_NUM_THREADS=1 ENOMOTO_MIP_THREADS=1 ENOMOTO_MIP_LOG=1 ENOMOTO_T_MIP_SEED=1 ENOMOTO_MIP_PACKALNS=0 ENOMOTO_T_CUT_RHS_NOISE=${a%/*} ENOMOTO_T_ROWERR_BOUNDROW=${a#*/} ENOMOTO_T_MIP_INT_ROWERR=1 python3 $R/scripts/run_miplib_benchmark.py --worker-ours $R/.miplib_cache/$n.mps --time-limit 60 --threads 1 2>&1 | grep -oE '"nodes": [0-9]+|lp_iters [0-9]+' | tail -2 | grep -oE '[0-9]+' | tr '\n' ',')
echo "$n $a $r"; done
