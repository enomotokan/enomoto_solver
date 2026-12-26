S=/tmp/claude-0/s/690987479085/scratchpad; export OPENBLAS_NUM_THREADS=1 ENOMOTO_MIP_THREADS=1 ENOMOTO_MIP_PACKALNS=0 PYTHONPATH=$S/libq/python; IFS=, read k s b <<<"$1"
echo "$k $b $(ENOMOTO_T_MIP_SEED=$s ENOMOTO_T_CUT_RHS_NOISE=${b%/*} ENOMOTO_T_ROWERR_BOUNDROW=${b#*/} timeout 60 python3 $S/bf/seqs.py $k 2>/dev/null | grep -a ^ANS)"
