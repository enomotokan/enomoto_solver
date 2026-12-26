# supportcase33 (当方の前処理後の式、当方は打ち切り値 -347.5): 衝突の学習とプールの大きさでノード数が変わるか。最後に種 1 だけ、全ノード・全候補の強分枝 (ノード数だけを見る)
S=/tmp/claude-0/s/096189777443/scratchpad; D=/home/user/enomoto_solver/analysis/losers3_20261226; export OPENBLAS_NUM_THREADS=1
while pgrep -f 'losers3_20261226/step10.sh$' >/dev/null; do sleep 5; done
C="ENOMOTO_MIP_COMPSPLIT=0 ENOMOTO_MIP_CUTOFF=-347.5"; P=supportcase33_opre
for s in 1 2 3; do
  python3 $D/run.py $S/pkl $P 1 $s 900 highs highs_pool1000 ENOMOTO_BENCH_HIGHS_OPT=random_seed=$s,mip_pool_soft_limit=1000
  python3 $D/run.py $S/pkl $P 1 $s 900 ours cut_base $C
  python3 $D/run.py $S/pkl $P 1 $s 900 ours cut_noconf $C ENOMOTO_MIP_NO_CONFLICTS=1
  python3 $D/run.py $S/pkl $P 1 $s 900 ours cut_litkeep $C ENOMOTO_T_MIP_LIT_CONFLICT_AGE=1000000000 ENOMOTO_T_MIP_LIT_CONFLICT_POOL=1000000
done
python3 $D/run.py $S/pkl $P 1 1 3600 ours cut_fullsb $C ENOMOTO_T_MIP_MINREL=1000000 ENOMOTO_T_MIP_SB_LOOKAHEAD=1000000 ENOMOTO_T_MIP_SB_MAXCAND=1000000 ENOMOTO_T_MIP_SB_BASE=1e15 ENOMOTO_T_MIP_SB_QUOT=1e6
