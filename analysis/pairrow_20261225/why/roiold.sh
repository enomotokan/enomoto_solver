S=/tmp/claude-0/s/096189777443/scratchpad; R=/home/user/enomoto_solver
for j in "3 0" "3 1" "5 0" "5 1"; do set -- $j; ( unset ${!ENOMOTO_@}; [ $2 = 1 ] && export ENOMOTO_MIP_SUBFIX_SAMEC=1
 export ENOMOTO_T_MIP_CUT_TIME_FRAC=0.5 ENOMOTO_DEBUG_SUBFIX_STAGE=1 ENOMOTO_MIP_LOG=1 ENOMOTO_MIP_THREADS=1 ENOMOTO_T_MIP_SEED=$1 OPENBLAS_NUM_THREADS=1 PYTHONPATH=$S/pkroi; cd /
 python3 $R/scripts/run_miplib_benchmark.py --worker-ours $R/.miplib_cache/roi5alpha10n8.mps --time-limit 300 --threads 1 2>$S/why/sf/roiold_s$1_c$2.log | tail -1 | cut -c1-200 | sed "s/^/s$1 c$2 /" ) & done; wait
cd $S/why/sf; for f in roiold*; do echo "== $f"; grep SFSTAGE $f | sed -E 's/nback [0-9]+ //; s/ step .*//' | uniq -c | awk '$1>1' | head -5; grep -E 'SUBFIX .*try' $f | cut -c1-230|head -4; done
