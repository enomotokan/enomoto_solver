# supportcase33 (最適値を与えた形): 木のカット・再スタートを切ったときのノード数 (analysis/proofcmp_20261222 の 2 節と同じ切り替え)
S=/tmp/claude-0/s/096189777443/scratchpad; D=/home/user/enomoto_solver/analysis/losers3_20261226; export OPENBLAS_NUM_THREADS=1
C="ENOMOTO_MIP_COMPSPLIT=0 ENOMOTO_MIP_CUTOFF=-347.5"
for s in 1 2 3; do
  python3 $D/highs_sol.py supportcase33 1 $s 900 mip_allow_cut_separation_at_nodes=false
  python3 $D/highs_sol.py supportcase33 1 $s 900 mip_allow_restart=false
  python3 $D/run.py $S/pkl supportcase33 1 $s 900 ours nosplit_cut_nsep $C ENOMOTO_MIP_NO_TREE_SEP=1
  python3 $D/run.py $S/pkl supportcase33 1 $s 900 ours nosplit_cut_ts $C ENOMOTO_T_MIP_TREE_SEP_RATE=0 ENOMOTO_T_MIP_TREE_SEP_TIME_FRAC=0.3 ENOMOTO_T_MIP_TREE_SEP_LP_FRAC=1
done
