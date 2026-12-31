# 1 回ぶん 2000〜5000 問に区切り、済んだ区切りは飛ばす (再起動に備える)
S=$1; X=$2; cd /home/user/enomoto_solver; export PYTHONPATH=$S/$X OPENBLAS_NUM_THREADS=1 S
( for i in $(seq 0 11); do echo "m$i mip 2000 $((1000000+i*2000)) simplex 1 -"; done
  for i in 0 1 2 3; do echo "l$i lp 5000 $((1100000+i*5000)) simplex 1 -"; echo "x$i lp 5000 $((1200000+i*5000)) ipm_crossover 1 -"; done
  for i in 0 1 2; do echo "i$i lp 5000 $((1300000+i*5000)) interior 1 -"; echo "e$i lp 5000 $((1400000+i*5000)) simplex 1 all"; done ) > $S/fz14.jobs
one(){ [ -f $S/fz14_$1.ok ] && return; WIDE_SOLVER=$5 ENOMOTO_MIP_THREADS=$6 WIDE_EQ=$7 python3 scripts/lp_fuzz_wide.py $3 $4 $2 2>/dev/null < /dev/null | grep -E "^(seed|bad)" > $S/fz14_$1.out && touch $S/fz14_$1.ok; }
export -f one; xargs -P4 -L1 bash -c 'one "$@"' _ < $S/fz14.jobs
for i in 0 1; do echo "q$i mip 2000 $((1500000+i*2000)) simplex 4 -"; done | xargs -P1 -L1 bash -c 'one "$@"' _
