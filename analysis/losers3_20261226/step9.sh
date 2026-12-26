# neos-933966 4T: 根のサブ MIP の手間の上限 (6 秒) を延ばす診断 (既定にする案ではない)。成果連動の打ち切りの札 e と組で 2 x 2 にする。種 4〜8 は FVQq の SUBSTOP の計測と重なるので回さない
S=/tmp/claude-0/s/096189777443/scratchpad; D=/home/user/enomoto_solver/analysis/losers3_20261226; export OPENBLAS_NUM_THREADS=1
while pgrep -f 'losers3_20261226/step8.sh$' >/dev/null; do sleep 5; done
for s in 1 2 3; do
  python3 $D/run.py $S/pkl neos-933966 4 $s 600 ours tmax60 ENOMOTO_T_MIP_SUBMIP_TIME_MAX=60
  python3 $D/run.py $S/pkl neos-933966 4 $s 600 ours tmax60_subae ENOMOTO_T_MIP_SUBMIP_TIME_MAX=60 ENOMOTO_MIP_SUBA_STOP=e
done
