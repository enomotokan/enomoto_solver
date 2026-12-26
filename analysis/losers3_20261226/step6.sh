# neos-933966: 根のサブ MIP の成果連動の打ち切りを、外の打ち切り値より良い解だけで数える既存の札 (SUBA_STOP=e、コードの変更なし) で切り分ける
S=/tmp/claude-0/s/096189777443/scratchpad; D=/home/user/enomoto_solver/analysis/losers3_20261226; export OPENBLAS_NUM_THREADS=1
for s in 1 2 3 4 5 6 7 8; do python3 $D/run.py $S/pkl neos-933966 4 $s 600 ours subae ENOMOTO_MIP_SUBA_STOP=e; done
for s in 1 2 3; do python3 $D/run.py $S/pkl neos-933966 1 $s 600 ours subae ENOMOTO_MIP_SUBA_STOP=e; done
