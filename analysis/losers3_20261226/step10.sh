# supportcase33 (当方の前処理後の式): 分岐の信頼度の設定を切り替える (analysis/proofcmp_20261222 の seymour1 と同じ値)
S=/tmp/claude-0/s/096189777443/scratchpad; D=/home/user/enomoto_solver/analysis/losers3_20261226; export OPENBLAS_NUM_THREADS=1
while pgrep -f 'losers3_20261226/step9.sh$' >/dev/null; do sleep 5; done
for s in 1 2 3; do
  python3 $D/run.py $S/pkl supportcase33_opre 1 $s 900 highs highs_rel0 ENOMOTO_BENCH_HIGHS_OPT=random_seed=$s,mip_pscost_minreliable=0
  python3 $D/run.py $S/pkl supportcase33_opre 1 $s 900 ours nosplit_rel16 ENOMOTO_MIP_COMPSPLIT=0 ENOMOTO_T_MIP_MINREL=16
done
