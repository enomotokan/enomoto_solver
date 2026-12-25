S=/tmp/claude-0/s/690987479085/scratchpad; R=/home/user/enomoto_solver; export PATH=$S/venv/bin:$PATH LIB=$S/libbf ENOMOTO_MIP_PACKALNS=0
arm() { case $1 in *0) echo ENOMOTO_T_MIP_FEASABS=0;; *1) echo ENOMOTO_T_MIP_FEASABS=1;; *3) echo ENOMOTO_T_MIP_FEASABS=1 ENOMOTO_T_ROWERR_FOLD=1 ENOMOTO_T_MIP_ROWERR_LP=1;; esac; case $1 in o*) echo ENOMOTO_T_PATH_BASE_AMAX_FREE=0;; esac; }
A="n0 n1 n3 o0 o1 o3"
for a in $A; do bash $S/fa/run.sh x1_$a 0 16000 1 3 $(arm $a); done
for a in $A; do bash $S/fa/run.sh xe_$a 0 8000 1 3 WIDE_EQ=all $(arm $a); done
for a in n0 n1 n3; do seq 0 100 5999 | xargs -P 3 -I{} env $(arm $a) PYTHONPATH=$LIB/python OPENBLAS_NUM_THREADS=1 ENOMOTO_MIP_REL_GAP=1e-9 ENOMOTO_MIP_THREADS=1 sh -c "ulimit -t 300; python3 $R/analysis/highsfix_20261211/fuzz_smallcoef.py 100 {} 5 2>/dev/null | grep -aE '^(BAD|UNSOLVED|bad)' > $S/fa/xs_${a}_{}.txt"
echo "smallcoef $a BAD $(cat $S/fa/xs_${a}_*.txt | grep -c ^BAD) UNS $(cat $S/fa/xs_${a}_*.txt | grep -c ^UNS) $(date -u +%H:%M)"; done
for a in $A; do bash $S/fa/run.sh x4_$a 0 2000 4 1 $(arm $a); done
