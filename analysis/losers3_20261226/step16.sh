# HiGHS の片方だけを切った木 (nogen = 双対証明からのカットなし、nosep = 木の分離なし、種 1〜3) を当方の既定でなぞり、どちらを切ると同じノードの LP の下界が並ぶかを見る。1 本ずつ
S=/tmp/claude-0/s/096189777443/scratchpad; D=/home/user/enomoto_solver/analysis/losers3_20261226; export OPENBLAS_NUM_THREADS=1; cd $D
C="ENOMOTO_MIP_COMPSPLIT=0 ENOMOTO_MIP_FOLD=0 ENOMOTO_MIP_CUTOFF=-347.5 ENOMOTO_MIP_REPLAY_LOG=1"
for s in 1 2 3; do for a in nogen nosep; do
  python3 hp2replay.py $S/h14_${a}_$s.err > $S/${a}_$s.replay
  python3 run.py $S/pkl supportcase33_hpre 1 $s 900 ours replay_$a $C ENOMOTO_MIP_BRANCH_REPLAY=$S/${a}_$s.replay
  python3 rpstrict.py $S/h14_${a}_$s.err $S/${a}_$s.replay logs/replay_${a}_supportcase33_hpre_t1_s$s.log.gz || true
done; done
