# HiGHS の既定の木 (種 1〜3) を、当方の既定と、木の分離を待ち行列から取り出すたびに回す形 (sepall) でなぞる。1 本ずつ
S=/tmp/claude-0/s/096189777443/scratchpad; D=/home/user/enomoto_solver/analysis/losers3_20261226; export OPENBLAS_NUM_THREADS=1; cd $D
C="ENOMOTO_MIP_COMPSPLIT=0 ENOMOTO_MIP_FOLD=0 ENOMOTO_MIP_CUTOFF=-347.5 ENOMOTO_MIP_REPLAY_LOG=1"
for s in 1 2 3; do
  python3 hp2replay.py $S/h14_base_$s.err > $S/base_$s.replay
  for a in replay_base replay_sepall; do
    e=; [ $a = replay_sepall ] && e="ENOMOTO_T_MIP_TREE_SEP_RATE=0 ENOMOTO_T_MIP_TREE_SEP_TIME_FRAC=10 ENOMOTO_T_MIP_TREE_SEP_LP_FRAC=0"
    python3 run.py $S/pkl supportcase33_hpre 1 $s 900 ours $a $C ENOMOTO_MIP_BRANCH_REPLAY=$S/base_$s.replay $e
    echo "== $a $s"; python3 rpana.py $S/base_$s.replay logs/${a}_supportcase33_hpre_t1_s$s.log.gz | cut -c1-400; python3 rptrend.py $S/base_$s.replay logs/${a}_supportcase33_hpre_t1_s$s.log.gz $S/hpre.gen
  done
done
