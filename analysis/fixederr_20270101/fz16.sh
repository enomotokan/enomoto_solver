S=$1; cd /home/user/enomoto_solver; export PYTHONPATH=$S/x16 OPENBLAS_NUM_THREADS=1 S WIDE_EQ=-
one(){ ENOMOTO_T_MIP_REPAIR_REFINE=$1 python3 scripts/lp_fuzz_wide.py 2000 $2 mip 2>/dev/null < /dev/null | grep -E "^(seed|bad)" > $S/fz16_$1_$2.out; }
export -f one; for i in $(seq 0 9); do for v in 1 0; do echo "$v $((1600000+i*2000))"; done; done | xargs -P4 -L1 bash -c 'one "$@"' _
