# 木の分離の長さの上限 (NODE_CUT_MAXLEN) を外すと、HiGHS との同じノードの LP の下界の差が埋まるか。種 1 の HiGHS の既定の木をなぞる 2 腕と、なぞらない腕 (種 1〜3)。1 本ずつ
S=/tmp/claude-0/s/096189777443/scratchpad; D=/home/user/enomoto_solver/analysis/losers3_20261226; export OPENBLAS_NUM_THREADS=1; cd $D
C="ENOMOTO_MIP_COMPSPLIT=0 ENOMOTO_MIP_FOLD=0 ENOMOTO_MIP_CUTOFF=-347.5"; R="ENOMOTO_MIP_REPLAY_LOG=1 ENOMOTO_MIP_BRANCH_REPLAY=$S/base_1.replay"
A="ENOMOTO_T_MIP_TREE_SEP_RATE=0 ENOMOTO_T_MIP_TREE_SEP_TIME_FRAC=10 ENOMOTO_T_MIP_TREE_SEP_LP_FRAC=0"; N=ENOMOTO_MIP_NODE_CUT_MAXLEN=0; P=supportcase33_hpre
python3 run.py $S/pkl $P 1 1 900 ours replay_nolen $C $R $N
python3 run.py $S/pkl $P 1 1 900 ours replay_sepall_nolen $C $R $A $N
python3 rpstrict.py $S/h14_base_1.err $S/base_1.replay logs/replay_{base,nolen,sepall,sepall_nolen}_${P}_t1_s1.log.gz
for a in nolen sepall_nolen; do zcat logs/replay_${a}_${P}_t1_s1.log.gz | grep -o "node diag:.*\|NODESEP stages.*"; done
[ "$1" = replay ] && exit
for s in 1 2 3; do python3 run.py $S/pkl $P 1 $s 900 ours c_def $C; python3 run.py $S/pkl $P 1 $s 900 ours c_nolen $C $N; done
