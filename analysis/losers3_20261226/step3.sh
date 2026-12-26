# supportcase33: 成分分け (COMPSPLIT) は外の打ち切り値を成分に渡さないので、step2 の札 cut は木に効いていなかった。成分分けを切って、打ち切り値の有無を比べる
S=/tmp/claude-0/s/096189777443/scratchpad; D=/home/user/enomoto_solver/analysis/losers3_20261226; export OPENBLAS_NUM_THREADS=1
for s in 1 2 3; do python3 $D/run.py $S/pkl supportcase33 1 $s 900 ours nosplit_cut ENOMOTO_MIP_COMPSPLIT=0 ENOMOTO_MIP_CUTOFF=-347.5; python3 $D/run.py $S/pkl supportcase33 1 $s 900 ours nosplit ENOMOTO_MIP_COMPSPLIT=0; done
