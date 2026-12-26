# supportcase33: 最適値を最初から与えて木だけを比べる。neos-933966: 4T の種を足し、当方の 1T も並べる
S=/tmp/claude-0/s/096189777443/scratchpad; D=/home/user/enomoto_solver/analysis/losers3_20261226; export OPENBLAS_NUM_THREADS=1
for s in 1 2 3; do python3 $D/run.py $S/pkl supportcase33 1 $s 900 ours cut ENOMOTO_MIP_CUTOFF=-347.5; python3 $D/highs_sol.py supportcase33 1 $s 900; done
for s in 4 5 6 7 8; do python3 $D/run.py $S/pkl neos-933966 4 $s 600 ours; python3 $D/run.py $S/pkl neos-933966 4 $s 600 highs; done
for s in 1 2 3; do python3 $D/run.py $S/pkl neos-933966 1 $s 600 ours; done
