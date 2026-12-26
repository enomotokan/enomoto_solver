# step12 の残りと、seymour1 1T を同じ手順で (当方 既定・強分枝なし・HiGHS の大きさの予算、HiGHS 既定・信頼度 0)。最後に supportcase33 の元の式で、最適値なしの予算の効き
S=/tmp/claude-0/s/096189777443/scratchpad; D=/home/user/enomoto_solver/analysis/losers3_20261226; export OPENBLAS_NUM_THREADS=1
bash $D/step12.sh
for s in 1 2 3; do
  python3 $D/run.py $S/pkl seymour1 1 $s 900 ours ours
  python3 $D/run.py $S/pkl seymour1 1 $s 900 ours sb0 ENOMOTO_T_MIP_SB_BASE=-1 ENOMOTO_T_MIP_SB_QUOT=0
  python3 $D/run.py $S/pkl seymour1 1 $s 900 ours sbhighs ENOMOTO_MIP_SB_BUDGET_HIGHS=1
  python3 $D/run.py $S/pkl seymour1 1 $s 900 highs highs
  python3 $D/run.py $S/pkl seymour1 1 $s 900 highs highs_rel0 ENOMOTO_BENCH_HIGHS_OPT=random_seed=$s,mip_pscost_minreliable=0
done
for s in 1 2 3; do python3 $D/run.py $S/pkl supportcase33 1 $s 900 ours sbhighs ENOMOTO_MIP_SB_BUDGET_HIGHS=1; done
