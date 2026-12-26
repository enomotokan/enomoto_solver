# step5 が 2 時間の上限で止まった残り (種 3 の当方 2 走)。step6 が途中で切れていたらその残りも (run.py は済みを飛ばす)
S=/tmp/claude-0/s/096189777443/scratchpad; D=/home/user/enomoto_solver/analysis/losers3_20261226; export OPENBLAS_NUM_THREADS=1
while pgrep -f 'losers3_20261226/step6.sh$' >/dev/null; do sleep 5; done
bash $D/step6.sh
C="ENOMOTO_MIP_COMPSPLIT=0 ENOMOTO_MIP_CUTOFF=-347.5"
python3 $D/run.py $S/pkl supportcase33 1 3 900 ours nosplit_cut_nsep $C ENOMOTO_MIP_NO_TREE_SEP=1
python3 $D/run.py $S/pkl supportcase33 1 3 900 ours nosplit_cut_ts $C ENOMOTO_T_MIP_TREE_SEP_RATE=0 ENOMOTO_T_MIP_TREE_SEP_TIME_FRAC=0.3 ENOMOTO_T_MIP_TREE_SEP_LP_FRAC=1
