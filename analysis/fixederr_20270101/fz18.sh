S=$1; cd /home/user/enomoto_solver; export PYTHONPATH=$S/x18 OPENBLAS_NUM_THREADS=1 S WIDE_EQ=-
one(){ ENOMOTO_T_MIP_REPAIR_REFINE=$1 ENOMOTO_T_NORMROW_SNAP=$1 ENOMOTO_T_TINY_EQ_ABS=$1 ENOMOTO_T_COEF_TIGHTEN_ROUND=$1 python3 scripts/lp_fuzz_wide.py 2000 $2 mip 2>/dev/null < /dev/null | grep -E "^(seed|bad)" > $S/fz18_$1_$2.out; }
export -f one; for i in $(seq 0 5); do for v in 1 0; do echo "$v $((1700000+i*2000))"; done; done | xargs -P4 -L1 bash -c 'one "$@"' _
