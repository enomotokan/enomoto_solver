# 小さい項の直し (29 節) と NODEINF (30 節) を入れた版 (libsn) で広い係数の一式を回す。比べる相手は all4.sh の n0・n3 (直列に 3 並列)
S=/tmp/claude-0/s/690987479085/scratchpad; R=/home/user/enomoto_solver; export PATH=$S/venv/bin:$PATH LIB=$S/libsn ENOMOTO_MIP_PACKALNS=0
arm() { case $1 in *0) echo ENOMOTO_T_MIP_FEASABS=0;; *3) echo ENOMOTO_T_MIP_FEASABS=1 ENOMOTO_T_ROWERR_FOLD=1 ENOMOTO_T_MIP_ROWERR_LP=1;; esac; }
for a in s0 s3; do bash $S/fa/run.sh xe_$a 0 8000 1 3 WIDE_EQ=all $(arm $a); done
for a in s0 s3; do bash $S/fa/run.sh x1_$a 0 16000 1 3 $(arm $a); done
for a in s0 s3; do seq 0 100 5999 | xargs -P 3 -I{} env $(arm $a) PYTHONPATH=$LIB/python OPENBLAS_NUM_THREADS=1 ENOMOTO_MIP_REL_GAP=1e-9 ENOMOTO_MIP_THREADS=1 sh -c "ulimit -t 300; python3 $R/analysis/highsfix_20261211/fuzz_smallcoef.py 100 {} 5 2>/dev/null | grep -aE '^(BAD|UNSOLVED|bad)' > $S/fa/xs_${a}_{}.txt"
echo "smallcoef $a BAD $(cat $S/fa/xs_${a}_*.txt | grep -c ^BAD) UNS $(cat $S/fa/xs_${a}_*.txt | grep -c ^UNS) $(date -u +%H:%M)"; done
bash $S/fa/run.sh xn_s0 0 4000 1 3 ENOMOTO_MIP_NO_PRESOLVE=1
bash $S/fa/run.sh xn_p0 0 4000 1 3 ENOMOTO_MIP_NO_PRESOLVE=1 ENOMOTO_T_SMALL_TERM_RELAX=0 ENOMOTO_T_MIP_NODEINF=0
