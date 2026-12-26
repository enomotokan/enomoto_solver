# 木の分離を HiGHS 並み (毎回・長さの上限なし) に、強分枝も HiGHS の量にすると、ノード数が HiGHS (7389/6990/7506) に届くか。種 1〜3、1 本ずつ。診断用で既定の案ではない
S=/tmp/claude-0/s/096189777443/scratchpad; D=/home/user/enomoto_solver/analysis/losers3_20261226; export OPENBLAS_NUM_THREADS=1; cd $D
C="ENOMOTO_MIP_COMPSPLIT=0 ENOMOTO_MIP_FOLD=0 ENOMOTO_MIP_CUTOFF=-347.5"; P=supportcase33_hpre; B=ENOMOTO_MIP_SB_BUDGET_HIGHS=1
A="ENOMOTO_T_MIP_TREE_SEP_RATE=0 ENOMOTO_T_MIP_TREE_SEP_TIME_FRAC=10 ENOMOTO_T_MIP_TREE_SEP_LP_FRAC=0 ENOMOTO_MIP_NODE_CUT_MAXLEN=0"
for s in 1 2 3; do
  python3 run.py $S/pkl $P 1 $s 1150 ours d_sb $C $B
  python3 run.py $S/pkl $P 1 $s 1150 ours d_sb_sep $C $B $A
done
