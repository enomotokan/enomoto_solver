# 新しい版 (整数判定の頭打ち + 近道の双対の確かめ) の数え。腕: 0=既定 1=FEASABS 3=FEASABS+ROWERR_FOLD+ROWERR_LP
S=/tmp/claude-0/s/690987479085/scratchpad; R=/home/user/enomoto_solver; export PATH=$S/venv/bin:$PATH LIB=$S/libfc ENOMOTO_MIP_PACKALNS=0
arm() { case $1 in 0) echo ENOMOTO_T_MIP_FEASABS=0;; 1) echo ENOMOTO_T_MIP_FEASABS=1;; 3) echo ENOMOTO_T_MIP_FEASABS=1 ENOMOTO_T_ROWERR_FOLD=1 ENOMOTO_T_MIP_ROWERR_LP=1;; esac; }
for a in 0 1 3; do bash $S/fa/run.sh w1_$a 0 16000 1 4 $(arm $a); done
for a in 0 1 3; do bash $S/fa/run.sh we_$a 0 8000 1 4 WIDE_EQ=all $(arm $a); done
for a in 0 1 3; do seq 0 100 5999 | xargs -P 4 -I{} env $(arm $a) PYTHONPATH=$LIB/python OPENBLAS_NUM_THREADS=1 ENOMOTO_MIP_REL_GAP=1e-9 ENOMOTO_MIP_THREADS=1 sh -c "ulimit -t 300; python3 $R/analysis/highsfix_20261211/fuzz_smallcoef.py 100 {} 5 2>/dev/null | grep -aE '^(BAD|UNSOLVED|bad)' > $S/fa/ws1_${a}_{}.txt"
echo "smallcoef 0-5999 1T 腕 $a BAD $(cat $S/fa/ws1_${a}_*.txt | grep -c ^BAD) UNS $(cat $S/fa/ws1_${a}_*.txt | grep -c ^UNS) $(date -u +%H:%M)"; done
for a in 0 1 3; do bash $S/fa/run.sh w4_$a 0 2000 4 1 $(arm $a); done
python3 $S/fa/p58b.py $S/fa/p58b.jsonl 120 4; date -u +%H:%M
