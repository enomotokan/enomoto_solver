# supportcase33 (当方の前処理後の式、打ち切り値 -347.5): 強分枝の量を予算で振る。sb0 = 木の強分枝なし (HiGHS の信頼度 0 と並べる)、sbhighs = HiGHS と同じ大きさの予算、sbfree = 予算なし (閾値 5・候補の打ち切りは既定)
# sb0_noconf は強分枝なし + 衝突の学習なし
S=/tmp/claude-0/s/096189777443/scratchpad; D=/home/user/enomoto_solver/analysis/losers3_20261226; export OPENBLAS_NUM_THREADS=1
C="ENOMOTO_MIP_COMPSPLIT=0 ENOMOTO_MIP_CUTOFF=-347.5"; P=supportcase33_opre
for s in 1 2 3; do
  python3 $D/run.py $S/pkl $P 1 $s 900 ours cut_sb0 $C ENOMOTO_T_MIP_SB_BASE=-1 ENOMOTO_T_MIP_SB_QUOT=0
  python3 $D/run.py $S/pkl $P 1 $s 900 ours cut_sbhighs $C ENOMOTO_MIP_SB_BUDGET_HIGHS=1
  python3 $D/run.py $S/pkl $P 1 $s 900 ours cut_sbfree $C ENOMOTO_T_MIP_SB_BASE=1e15
  python3 $D/run.py $S/pkl $P 1 $s 900 ours cut_sb0_noconf $C ENOMOTO_T_MIP_SB_BASE=-1 ENOMOTO_T_MIP_SB_QUOT=0 ENOMOTO_MIP_NO_CONFLICTS=1
done
