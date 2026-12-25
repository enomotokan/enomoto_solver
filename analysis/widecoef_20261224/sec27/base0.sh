# 直しなし (libf0) の同じ fuzz と、4T の発火の数え
S=/tmp/claude-0/s/690987479085/scratchpad; R=/home/user/enomoto_solver; export PATH=$S/venv/bin:$PATH LIB=$S/libf0 ENOMOTO_MIP_PACKALNS=0
while pgrep -f 'fa/(p58b|ffcount).py' >/dev/null; do sleep 10; done; date -u
bash $S/fa/run.sh wb1 0 16000 1 4 ENOMOTO_T_MIP_FEASABS=0
bash $S/fa/run.sh wbe 0 8000 1 4 WIDE_EQ=all
seq 0 100 5999 | xargs -P 4 -I{} env PYTHONPATH=$LIB/python OPENBLAS_NUM_THREADS=1 ENOMOTO_MIP_REL_GAP=1e-9 ENOMOTO_MIP_THREADS=1 sh -c "ulimit -t 300; python3 $R/analysis/highsfix_20261211/fuzz_smallcoef.py 100 {} 5 2>/dev/null | grep -aE '^(BAD|UNSOLVED|bad)' > $S/fa/wbs1_{}.txt"
echo "smallcoef 直しなし BAD $(cat $S/fa/wbs1_*.txt | grep -c ^BAD) UNS $(cat $S/fa/wbs1_*.txt | grep -c ^UNS) $(date -u +%H:%M)"
bash $S/fa/run.sh wb4 0 2000 4 1 ENOMOTO_T_MIP_FEASABS=0
python3 $S/fa/ffcount.py 4 300 libfd 1; date -u
